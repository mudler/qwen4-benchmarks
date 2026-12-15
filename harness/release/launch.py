import os
from pathlib import Path


def prepare(arm, model, slots, port, folder):
    root = folder.resolve() / "frontend"
    for d in ("home", "models", "data", "backends", "gen", "up", "config"):
        (root / d).mkdir(parents=True, exist_ok=True)
    file = Path(model)
    paths = file.parent.glob("*.gguf") if file.parent.name == "Q8_0" else [file]
    for path in paths:
        (root / "models" / path.name).symlink_to(path.resolve())
    yaml = (
        Path("qwen4.yaml")
        .read_text()
        .replace("parallel:1", f"parallel:{slots}")
        .replace("v2.gguf", file.name)
    )
    (root / "models/qwen4.yaml").write_text(yaml)
    (folder / "model.yaml").write_text(yaml)
    libs = [Path(arm) / "build/bin"]
    env = {
        "HOME": str(root / "home"),
        "TMPDIR": str(root),
        "LD_LIBRARY_PATH": ":".join(str(p.resolve()) for p in libs)
        + ":"
        + os.getenv("LD_LIBRARY_PATH", ""),
    }
    binary = Path(arm) / "local-ai"
    grpc = Path(arm) / "gen/grpc-server"
    cmd = [
        str(binary.resolve()),
        "run",
        "--address",
        f"localhost:{port}",
        "--models-path",
        str(root / "models"),
        "--data-path",
        str(root / "data"),
        "--backends-path",
        str(root / "backends"),
        "--generated-content-path",
        str(root / "gen"),
        "--upload-path",
        str(root / "up"),
        "--localai-config-dir",
        str(root / "config"),
        "--external-grpc-backends",
        f"llama-cpp:{grpc.resolve()}",
        "--disable-web-ui",
        "--log-level",
        "debug",
    ]
    return cmd, env
