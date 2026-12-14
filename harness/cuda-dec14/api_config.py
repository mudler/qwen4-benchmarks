"""Write one model configuration to standard output."""

import argparse
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "draft/http-native/http/qwen4.yaml"
SHARD = "Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf"


def render(profile, streams):
    if profile == "bare":
        return f"name: qwen4\nbackend: llama-cpp\nparameters:\n  model: {SHARD}\n"
    lines = TEMPLATE.read_text().replace("parallel:1", f"parallel:{streams}").splitlines()
    if profile.startswith("q8"):
        remove = ("gpu_layers:", "mmap:", "  - fit:", "  - lazy_mode:", "  - override_tensor:")
        lines = [line.replace("v2.gguf", SHARD) for line in lines if not line.startswith(remove)]
        lines.append("  - verbosity:4")
    if profile.endswith("-off"):
        lines.append("  - spec_mode:off")
    elif profile == "apex-explicit":
        lines[lines.index("  - spec_type:none")] = "  - spec_type:draft-mtp"
    else:
        lines.remove("  - spec_type:none")
        if profile.endswith("-explicit"):
            lines.append("  - spec_type:draft-mtp")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["bare", "q8-auto", "q8-off", "q8-explicit",
                                            "apex-auto", "apex-off", "apex-explicit"])
    parser.add_argument("streams", type=int, choices=[1, 4, 8])
    args = parser.parse_args()
    print(render(args.profile, args.streams), end="")
