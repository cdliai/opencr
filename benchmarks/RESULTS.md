# Turkish OCR on Official Gazette pages

We used the independent [TurkishOCR-Bench transcripts](https://huggingface.co/datasets/moganai/TurkishOCR-Bench) and [prerecorded predictions](https://github.com/moganai/TurkishOCR-Bench/tree/f4ea2052e8d67c406c40780210cad6cc5010ac6e/model_ciktilari) from the MoganAI benchmark team. The authors report human verification. Use these pages only for evaluation. Keep the original attribution and check the source terms for each item.

| Published predictions | Matched pages | Character edits | CER | Word edits | WER |
|---|---:|---:|---:|---:|---:|
| DeepSeek-OCR-2 | 50/50 | 22,303 | 13.28% | 4,361 | 20.38% |
| PaddleOCR-VL-1.6 | 50/50 | 15,420 | 9.18% | 2,850 | 13.32% |
| MoganOCR-TR | 50/50 | 3,516 | 2.09% | 795 | 3.71% |

Within each of `resmi_eski` and `resmi_yeni`, take the first 25 IDs in lexical order. Match the source document and physical page. OpenCR sums edit counts over 167,918 NFC characters and 21,403 whitespace-delimited words. Markdown and line breaks count toward character edits. Formatting differences can dominate the score. These are literal transcription distances on a narrow sample. The upstream benchmark uses different metrics. Its authors also developed MoganOCR-TR.

We did not run an OpenCR server or measure its end-to-end accuracy, latency or hardware costs. A fresh inference comparison should record model settings, prompt, renderer and hardware. The commands below download only public evaluation inputs to your own machine. Do not commit them.

```sh
curl -fL https://huggingface.co/datasets/moganai/TurkishOCR-Bench/resolve/21ddad539033040d797fa3954601209a2e43eecc/metadata.jsonl -o metadata.jsonl
curl -fL https://codeload.github.com/moganai/TurkishOCR-Bench/tar.gz/f4ea2052e8d67c406c40780210cad6cc5010ac6e -o predictions.tar.gz
python3 -m benchmarks.gazette metadata.jsonl predictions.tar.gz
```
