"""Archive geometry is part of the on-disk format. Keep historical values."""
step = 1_000_000
files_x_folder = 50_000

# Default size of a manual generation run.
files_to_generate = 400
v4_step = 5 * step
v4_files_x_folder = files_x_folder // 5
