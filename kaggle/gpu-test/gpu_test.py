import subprocess
print(subprocess.run(["nvidia-smi"], capture_output=True, text=True).stdout)
try:
    import torch
    print("torch", torch.__version__, "cuda available:", torch.cuda.is_available())
    if torch.cuda.is_available():
        print("device:", torch.cuda.get_device_name(0), "count:", torch.cuda.device_count())
except Exception as e:
    print("torch check failed:", e)
