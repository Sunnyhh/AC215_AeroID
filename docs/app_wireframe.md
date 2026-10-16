# AeroID App Wireframe (MS2)

## Screen 1: Upload

```
+--------------------------------------------------+
| AeroID                                           |
| Upload a photo of an aircraft to identify its    |
| type.                                            |
|                                                  |
|  +--------------------------------------------+  |
|  |   Drop an image here or click to choose    |  |
|  +--------------------------------------------+  |
|  [ image preview ]                               |
|  [ Identify aircraft ]                           |
+--------------------------------------------------+
```

## Screen 2: Result (same page, below upload)

```
+--------------------------------------------------+
|  FINAL ANSWER:  Boeing 737-800                   |
|  ViT prediction and registry lookup agree.       |
|                                                  |
|  +-------------+ +-------------+ +-------------+ |
|  | Vision (ViT)| | OCR         | | Registry    | |
|  | 737-800 87% | | N12345      | | 737-800 ✓   | |
|  +-------------+ +-------------+ +-------------+ |
+--------------------------------------------------+
```

## Flow

```
Browser --(POST /predict, image)--> FastAPI (aeroid-app)
                                      |-- ViT model      (always)
                                      |-- OCR            (always)
                                      |-- Registry lookup (if OCR read a reg)
                                      '-- LLM: weighs the evidence -> final answer
Browser <--(JSON: vit, ocr, registry, final)--
```

In MS2 the four steps on the right are stubbed; the response shape is final.
