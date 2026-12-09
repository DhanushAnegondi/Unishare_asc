# Hardware and limits

## This laptop (measured in the tinyGPT project, 2026-11-16)

- GPU: NVIDIA GTX 1650, 4 GB. CPU: i5-10300H. RAM: 15.8 GB. Windows 11.
- Python 3.11, `uv`, torch with CUDA 12.6 wheels works.
- fp32 only on this GPU: no mixed precision or fp16 training.
- A 6-layer, 384-wide, 256-context character model trains at batch 32 with about 2.1 GB peak
  GPU memory; batch 64 ran out of memory (about 3.9 GB needed).
- Run one heavy job at a time and leave GPU headroom. Several agents in parallel have frozen the
  desktop app on this machine; agents run one at a time.

## Rules of thumb (estimates, to be replaced by a measured fit check)

| What | Estimate |
|---|---|
| fp32 weights | 4 bytes per parameter: 100 M parameters is about 0.4 GB |
| Training memory | several times the weights (activations, gradients, optimizer state); measure one batch |
| 4-bit quantized file | about 0.6 GB per billion parameters |
| Fully on the 4 GB GPU, 4-bit, inference | up to about 3 B to 4 B parameters |
| 7 B to 12 B at 4-bit | about 4 GB to 8 GB: CPU with partial GPU offload in 16 GB RAM, slow, inference only |
| 70 B at 4-bit | about 40 GB: does not fit this laptop or a free Colab GPU |
| Free Colab GPU | commonly a 16 GB T4; session limits apply; check the runtime you are given |

These are planning numbers. Before a claim, measure: parameter count from the model, file size
from the Hub, peak memory from a one-batch dry run (`torch.cuda.max_memory_allocated`).

## Not verified on this machine yet

- bitsandbytes 4-bit loading on Windows with this GPU.
- llama.cpp with GPU offload.

Verify the one a paper needs in that paper's first sprint and record the result here.
