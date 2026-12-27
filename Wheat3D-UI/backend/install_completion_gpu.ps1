Write-Host "Installing PyTorch CUDA 12.6 build for Wheat3D V2.4..."
python -m pip install torch --index-url https://download.pytorch.org/whl/cu126
Write-Host "Verification:"
python -c "import torch; print('Torch:', torch.__version__); print('CUDA:', torch.cuda.is_available()); print('GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
