import hashlib
import io
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from aeroid_app import contributors, registration_types, storage, taxonomy
from aeroid_app.api import app
from aeroid_app.registration import normalize

# The script that generates registration_types.json is not part of the installed package.
sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import build_registration_types as build

client = TestClient(app)
PASSCODE = "test-shared-passcode"


@pytest.fixture(autouse=True)
def uploads_dir(tmp_path, monkeypatch):
    """Each test gets an empty local upload store with a passcode and two contributors."""
    monkeypatch.setenv("AEROID_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("AEROID_2026_URI", raising=False)
    storage._store_for.cache_clear()
    contributors.clear_cache()
    contributors.set_passcode(PASSCODE)
    contributors.add("sunny")
    contributors.add("allen")
    yield tmp_path / "aeroid_2026" / "uploads"
    storage._store_for.cache_clear()
    contributors.clear_cache()


def photo(colour=(120, 160, 200), fmt="JPEG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (640, 480), colour).save(buffer, format=fmt)
    return buffer.getvalue()


def signed(who="sunny", passcode=PASSCODE):
    return {"X-Contribute-Passcode": passcode, "X-Contribute-Name": who}


def upload(data=None, name="DSC_0412.jpg", content_type="image/jpeg", headers=None, **fields):
    form = {"variant": "A319", "registration": "g eupt", **fields}
    return client.post("/contribute", data=form, headers=signed() if headers is None else headers,
                       files={"file": (name, photo() if data is None else data, content_type)})


# ---------- Registration rules ----------
@pytest.mark.parametrize("typed, stored", [
    ("g eupt", "G-EUPT"), ("GEUPT", "G-EUPT"), ("g-eupt", "G-EUPT"),
    ("n123ab", "N123AB"), ("N-123AB", "N123AB"), ("ja8089", "JA8089"),
    ("cstua", "CS-TUA"), ("cgabc", "C-GABC"), ("a6eda", "A6-EDA"), ("rpc1234", "RP-C1234"),
])
def test_registration_has_one_stored_form(typed, stored):
    assert normalize(typed) == (stored, True)


@pytest.mark.parametrize("typed, stored", [("zj914", "ZJ914"), ("MM7286", "MM7286"),
                                           ("86-0123", "86-0123"), ("30+68", "30+68")])
def test_unknown_pattern_is_kept_but_not_recognised(typed, stored):
    assert normalize(typed) == (stored, False)


@pytest.mark.parametrize("typed", ["", "   ", "G_EUPT", "ABCDEFGHIJKL", "--"])
def test_registration_rejects_impossible_input(typed):
    with pytest.raises(ValueError):
        normalize(typed)


# ---------- Aircraft types ----------
def test_taxonomy_is_fgvc_plus_the_extra_types():
    classes = taxonomy.load_classes()
    assert len(classes) == len(taxonomy.variants()) > 100
    by_variant = {c["variant"]: c for c in classes}
    assert sum(c["fgvc_variant"] == c["variant"] for c in classes) == 100  # FGVC's own
    # Newer aircraft have no FGVC class; finer variants point at the one they fall under.
    assert by_variant["787-9"]["label"] == "Boeing 787-9" and by_variant["787-9"]["fgvc_variant"] is None
    assert by_variant["A350-1000"]["family"] == "A350"
    assert by_variant["777-300ER"]["fgvc_variant"] == "777-300"
    assert by_variant["777-200LR"]["fgvc_variant"] == "777-200"
    assert "B77W" in by_variant["777-300ER"]["aliases"]
    assert "777-300ER" not in by_variant["777-300"]["aliases"]  # no longer folded into 777-300
    assert by_variant["737-800"]["label"] == "Boeing 737-800"
    assert by_variant["Boeing 717"]["label"] == "Boeing 717"
    assert "A333" in by_variant["A330-300"]["aliases"]


# ---------- Pages and lookups ----------
def test_page_and_config():
    page = client.get("/contribute")
    assert page.status_code == 200 and "Contribute photos" in page.text
    config = client.get("/contribute/config").json()
    assert config["max_upload_mb"] == 30
    assert config["other"] == "other" and len(config["classes"]) == len(taxonomy.variants())


def test_registration_lookup():
    found = client.get("/contribute/registration", params={"value": "n123ab"}).json()
    assert (found["registration"], found["recognised"]) == ("N123AB", True)
    assert client.get("/contribute/registration", params={"value": "zj914"}).json()["recognised"] is False
    assert client.get("/contribute/registration", params={"value": "G_EUPT"}).status_code == 422


@pytest.mark.parametrize("typed, types", [
    ("n719an", ["777-300ER"]),                    # the code B77W means one type
    ("9v sma", ["A350-900"]),
    ("n851gt", ["747-8F"]),                       # B748, and the model text says freighter
    ("d-abya", ["747-8F", "747-8I"]),             # B748 with no sign either way
    ("n772ua", ["777-200", "777-200ER"]),
    ("zz-zzz", []),                               # not in the database
])
def test_registration_gives_the_aircraft_type(typed, types):
    assert client.get("/contribute/registration", params={"value": typed}).json()["types"] == types


def test_registration_types_file_only_names_our_types():
    table = registration_types._table()
    assert len(table) > 100_000
    assert {t for types in table.values() for t in types} <= taxonomy.variants()
    stored = [normalize(r)[0] for r in list(table)[:2000]]
    assert stored == list(table)[:2000]            # keys are in the stored form the page sends


@pytest.mark.parametrize("code, model, expected", [
    ("B738", "737-8AS", ["737-800"]),
    ("B738", "737-8F2", ["737-800"]),              # F2 is a customer code, not a freighter
    ("B738", "737-8AS(BCF)", ["737-800F"]),
    ("B763", "767-34AF", ["767-300F"]),
    ("B763", "767-316F(ER)", ["767-300F"]),
    ("B763", "767 332ER", ["767-300ER"]),
    ("B763", "767-322", ["767-300", "767-300ER", "767-300F"]),   # ER is often left out
    ("B772", "Boeing 777-236", ["777-200", "777-200ER"]),
    ("B77L", "777-FS2", ["777F"]),
    ("B77L", "777-21HLR", ["777-200LR"]),
    ("A332", "A330-243F", ["A330-200F"]),
    ("A332", "A330 243", ["A330-200"]),
    ("A332", "", ["A330-200", "A330-200F"]),
    ("A306", "A300F4-605R", ["A300-600F"]),
    ("MD11", "MD-11F", ["MD-11F"]),
    ("B77W", "", ["777-300ER"]),
])
def test_type_code_and_model_text_decide_the_type(code, model, expected):
    assert build.decide(code, model, build.code_table()[code]) == expected


# ---------- Uploads ----------
def test_upload_saves_original_and_record(uploads_dir):
    data = photo()
    r = upload(data)
    assert r.status_code == 200
    body = r.json()
    digest = hashlib.sha256(data).hexdigest()
    assert body == {"image_id": "f" + digest[:8], "duplicate": False,
                    "registration": "G-EUPT", "variant": "A319", "warnings": []}
    assert (uploads_dir / f"{body['image_id']}.jpg").read_bytes() == data  # untouched original
    record = json.loads((uploads_dir / f"{body['image_id']}.json").read_text())
    assert record["original_filename"] == "DSC_0412.jpg"
    assert record["sha256"] == digest and (record["width"], record["height"]) == (640, 480)
    assert record["reg_legible"] == "yes" and record["reg_recognised"] is True
    assert record["photographer"] == "sunny" and record["other_type"] is None


def test_same_photo_gets_same_id_and_updates_label(uploads_dir):
    first = upload(variant="A319").json()
    second = upload(variant="A320", name="renamed.jpg").json()
    assert second["image_id"] == first["image_id"] and second["duplicate"] is True
    assert len(list(uploads_dir.glob("*.json"))) == 1
    assert json.loads((uploads_dir / f"{first['image_id']}.json").read_text())["variant"] == "A320"


def test_no_registration_and_other_type(uploads_dir):
    r = upload(registration="", variant="other", other_type="A320neo")
    record = json.loads((uploads_dir / f"{r.json()['image_id']}.json").read_text())
    assert record["registration"] is None and record["reg_legible"] == "no"
    assert record["variant"] == "other" and record["other_type"] == "A320neo"


@pytest.mark.parametrize("variant", ["787-9", "A350-900", "777-300ER", "777-200LR", "737 MAX 8"])
def test_newer_types_are_saved_as_their_own_label(uploads_dir, variant):
    r = upload(registration="", variant=variant)
    assert r.status_code == 200 and r.json()["variant"] == variant
    record = json.loads((uploads_dir / f"{r.json()['image_id']}.json").read_text())
    assert record["variant"] == variant and record["other_type"] is None


def test_png_keeps_its_extension(uploads_dir):
    r = upload(photo(fmt="PNG"), name="shot.png", content_type="image/png")
    assert (uploads_dir / f"{r.json()['image_id']}.png").is_file()


@pytest.mark.parametrize("fields, status", [
    ({"variant": "A330-343"}, 422),            # not a listed name: must be picked from the list
    ({"variant": "other"}, 422),               # "other" without saying which aircraft
    ({"registration": "G_EUPT"}, 422),
    ({"reg_legible": "no"}, 422),              # contradicts a typed registration
])
def test_bad_labels_are_rejected(uploads_dir, fields, status):
    assert upload(**fields).status_code == status
    assert not list(uploads_dir.glob("*"))


def test_bad_files_are_rejected(uploads_dir, monkeypatch):
    assert upload(b"not an image").status_code == 400
    assert upload(b"").status_code == 400
    gif = io.BytesIO()
    Image.new("RGB", (8, 8)).save(gif, format="GIF")
    assert upload(gif.getvalue(), name="a.gif", content_type="image/gif").status_code == 415
    monkeypatch.setattr("aeroid_app.contribute.MAX_UPLOAD_BYTES", 100)
    assert upload().status_code == 413
    assert not list(uploads_dir.glob("*"))


def test_known_registrations_and_conflict_warning():
    upload(photo((1, 2, 3)), variant="A319")
    upload(photo((4, 5, 6)), registration="n123ab", variant="other", other_type="737 MAX 8")
    assert client.get("/contribute/registrations", headers=signed()).json() == {
        "G-EUPT": "A319", "N123AB": "other: 737 MAX 8"}
    # A different photo of G-EUPT labelled as another type is saved, with a warning.
    r = upload(photo((7, 8, 9)), variant="A320")
    assert r.status_code == 200 and "saved earlier as A319" in r.json()["warnings"][0]


def test_known_registrations_survive_restart():
    upload()
    storage._store_for.cache_clear()  # a new server process reads the records from the store
    assert client.get("/contribute/registrations", headers=signed()).json() == {"G-EUPT": "A319"}


# ---------- Shared passcode and name list ----------
def test_name_comes_from_the_list(uploads_dir):
    """Nobody types a name: it is picked from the list, so it is always spelled the same."""
    assert client.get("/contribute/names", headers=signed()).json() == {"names": ["allen", "sunny"]}
    r = upload(headers=signed("allen"), photographer="Someone Else")  # a typed name is ignored
    record = json.loads((uploads_dir / f"{r.json()['image_id']}.json").read_text())
    assert record["photographer"] == "allen"


@pytest.mark.parametrize("who", ["Sunny", "SUNNY", "sunny ", "stranger", ""])
def test_name_not_on_the_list_is_refused(uploads_dir, who):
    assert upload(headers=signed(who)).status_code == 403
    assert not list(uploads_dir.glob("*"))


@pytest.mark.parametrize("headers", [{}, {"X-Contribute-Name": "sunny"},
                                     {"X-Contribute-Passcode": "wrong", "X-Contribute-Name": "sunny"}])
def test_wrong_passcode_is_refused_everywhere(uploads_dir, headers):
    assert upload(headers=headers).status_code == 401
    assert client.get("/contribute/names", headers=headers).status_code == 401
    assert client.get("/contribute/registrations", headers=headers).status_code == 401
    assert not list(uploads_dir.glob("*"))


def test_no_passcode_set_means_no_access(tmp_path, monkeypatch):
    monkeypatch.setenv("AEROID_DATA_DIR", str(tmp_path / "fresh"))  # a store nobody has set up
    storage._store_for.cache_clear()
    contributors.clear_cache()
    assert client.get("/contribute/names", headers=signed()).status_code == 401
    assert upload().status_code == 401


def test_passcode_is_stored_only_as_a_salted_hash(uploads_dir):
    stored = (uploads_dir.parent / "contributors.json").read_text()
    data = json.loads(stored)
    assert data["names"] == ["allen", "sunny"] and set(data["passcode"]) == {"salt", "hash"}
    assert PASSCODE not in stored


def test_new_passcode_replaces_the_old_one():
    new = contributors.set_passcode()
    assert contributors.passcode_ok(new) and not contributors.passcode_ok(PASSCODE)
    assert client.get("/contribute/names", headers=signed()).status_code == 401
    assert client.get("/contribute/names", headers=signed(passcode=new)).status_code == 200
    with pytest.raises(ValueError, match="at least 8"):
        contributors.set_passcode("short")


def test_one_person_one_spelling():
    with pytest.raises(ValueError, match="already on the list"):
        contributors.add("Sunny")
    with pytest.raises(ValueError):
        contributors.add("bad/name")
    assert contributors.names() == ["allen", "sunny"]


def test_removed_contributor_cannot_upload():
    contributors.remove("allen")
    assert upload(headers=signed("allen")).status_code == 403
    with pytest.raises(ValueError, match="No contributor"):
        contributors.remove("allen")


def test_contributors_command(capsys, monkeypatch):
    contributors.main(["add", "jeff"])
    contributors.main(["list"])
    assert capsys.readouterr().out.split("\n")[1:5] == ["Passcode: set", "allen", "jeff", "sunny"]
    contributors.main(["remove", "jeff"])
    assert contributors.names() == ["allen", "sunny"]
    with pytest.raises(SystemExit):
        contributors.main(["add", "sunny"])

    # Several names at once: the new ones are added even though one is a duplicate.
    with pytest.raises(SystemExit):
        contributors.main(["add", "Jeff Dai", "Sunny", "Saurabh Saugar"])
    assert contributors.names() == ["allen", "Jeff Dai", "Saurabh Saugar", "sunny"]
    assert "Sunny: 'sunny' is already on the list." in capsys.readouterr().err

    capsys.readouterr()
    contributors.main(["passcode"])
    generated = capsys.readouterr().out.splitlines()[0].rsplit(": ", 1)[1]
    assert contributors.passcode_ok(generated)

    monkeypatch.setattr(contributors.getpass, "getpass", lambda prompt: "chosen-by-the-team")
    contributors.main(["passcode", "--choose"])
    assert contributors.passcode_ok("chosen-by-the-team") and not contributors.passcode_ok(generated)
    assert "chosen-by-the-team" not in capsys.readouterr().out


def test_contribution_is_logged(capsys):
    upload()
    upload(variant="nope")
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert any(line["message"] == "contribution" and line["variant"] == "A319"
               and line["photographer"] == "sunny" for line in lines)
    assert any(line["message"] == "contribute_rejected" and line["severity"] == "WARNING" for line in lines)


# ---------- Cloud storage ----------
class FakeBlob:
    def __init__(self, objects, name):
        self.objects, self.name = objects, name

    def upload_from_string(self, data, content_type=None):
        self.objects[self.name] = data

    def exists(self):
        return self.name in self.objects

    def download_as_bytes(self):
        return self.objects[self.name]


class FakeBucket:
    def __init__(self):
        self.objects = {}

    def blob(self, name):
        return FakeBlob(self.objects, name)

    def list_blobs(self, prefix):
        return [FakeBlob(self.objects, name) for name in sorted(self.objects) if name.startswith(prefix)]


def test_gcs_store_uses_the_same_layout(monkeypatch):
    """With a gs:// AEROID_2026_URI the photo and record land under <prefix>/uploads/."""
    from google.cloud import storage as gcs

    bucket = FakeBucket()
    monkeypatch.setattr(gcs, "Client", lambda: type("Client", (), {"bucket": lambda self, name: bucket})())
    monkeypatch.setenv("AEROID_2026_URI", "gs://test-bucket/aeroid_2026")
    contributors.set_passcode(PASSCODE)  # the passcode and name list live in the bucket too
    contributors.add("jeff")
    image_id = upload(headers=signed("jeff")).json()["image_id"]
    assert sorted(bucket.objects) == ["aeroid_2026/contributors.json", f"aeroid_2026/uploads/{image_id}.jpg",
                                      f"aeroid_2026/uploads/{image_id}.json"]
    storage._store_for.cache_clear()
    assert client.get("/contribute/registrations", headers=signed("jeff")).json() == {"G-EUPT": "A319"}
