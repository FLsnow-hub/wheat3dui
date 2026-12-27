# WheatPC-SSL-MaskedInpainting

This is a real trainable self-supervised completion baseline for Wheat3D.

- Training data: only partial wheat point clouds.
- No complete point-cloud ground truth is required.
- Self-supervision: randomly remove a coherent spatial patch, predict the removed observed patch, and optimize Chamfer distance.
- Network: PointNet-style encoder + coarse-to-fine folding decoder.
- Implementation: pure PyTorch, no PyTorch3D / pointops / custom CUDA build.

## Important scientific boundary

A checkpoint does **not** exist until you train one on your wheat data. The web UI will keep the completion function disabled/not-ready until `completion/checkpoints/wheatpc_ssl_best.pt` exists. This prevents fake completion demonstrations.

The reported `proxyChamfer` is computed against a synthetically masked observed region. It is a self-supervised consistency metric, not a true error to an unknown complete wheat point cloud.
