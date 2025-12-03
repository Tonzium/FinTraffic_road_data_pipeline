# Extend NVIDIA TensorFlow runtime image
FROM nvcr.io/nvidia/tensorflow:25.01-tf2-py3

# Optional: avoid interactive prompts
ENV DEBIAN_FRONTEND=noninteractive

# Upgrade pip and install Python build deps quickly
RUN python -m pip install --upgrade pip setuptools wheel

# Copy requirements and install them (I will not use uv because its not own project, more like side quest)
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Create a working directory and set it
WORKDIR /workspace

# Default entry (interactive shell)
CMD ["/bin/bash"]
