# Config and test seams

## Config as a frozen dataclass
```python
from dataclasses import asdict, dataclass

@dataclass(frozen=True)
class ModelConfig:
    vocab_size: int
    block_size: int = 128
    n_layer: int = 4
    n_head: int = 4
    n_embd: int = 128
    dropout: float = 0.1

    def __post_init__(self) -> None:
        if self.n_embd % self.n_head != 0:
            raise ValueError("n_embd must be divisible by n_head")
```
`asdict(config)` goes into every checkpoint and metrics file, so a result always names the model that produced it.

## Seed and device seam
```python
def get_batch(data: torch.Tensor, block_size: int, batch_size: int,
              generator: torch.Generator, device: str) -> tuple[torch.Tensor, torch.Tensor]: ...
```
Tests pass a seeded generator and `device="cpu"`; training passes `cuda` when available. Nothing seeds globally at import.

## Model factory seam for a web app
```python
def create_app(models: dict[str, LoadedModel]) -> FastAPI: ...
```
Tests build a tiny untrained model and pass it in; `scripts/serve.py` loads real checkpoints. Importing the module loads nothing.

## Windows notes
- `open(path, encoding="utf-8")`, `Path.read_text(encoding="utf-8")`.
- Console is cp1252: keep printed output ASCII, or run with `PYTHONIOENCODING=utf-8`.
- Use `.venv/Scripts/python.exe`.
- `DataLoader(num_workers>0)` spawns processes on Windows and needs `if __name__ == "__main__":`; index tensors directly for small in-memory corpora.
- GTX 16xx cards can produce NaN under fp16 autocast: train in fp32 unless a run proves otherwise.
