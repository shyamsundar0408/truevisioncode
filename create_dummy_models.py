import os

try:
    import torch
    import torch.nn as nn

    class Dummy(nn.Module):
        def __init__(self):
            super().__init__()
            self.linear = nn.Linear(10, 1)

    os.makedirs("converted_models", exist_ok=True)
    dummy = Dummy().state_dict()

    for name in ["xception", "efficientnet", "swin", "cnn_transformer", "cross_attention"]:
        path = os.path.join("converted_models", f"{name}_converted.pth")
        torch.save(dummy, path)
        print("Saved (torch) ->", path)

except Exception as e:
    print("Torch not available or error:", e)
    os.makedirs("converted_models", exist_ok=True)
    for name in ["xception", "efficientnet", "swin", "cnn_transformer", "cross_attention"]:
        path = os.path.join("converted_models", f"{name}_converted.pth")
        with open(path, "wb") as f:
            f.write(b"dummy")
        print("Saved (placeholder) ->", path)

print("Done.")
