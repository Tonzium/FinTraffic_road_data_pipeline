# Set python
FROM python:3.12

# Set work directory
WORKDIR /app

# Install uv & jupyter
RUN pip install --upgrade pip && pip install uv && pip install matplotlib

# get deps
COPY pyproject.toml uv.lock* ./

# sync deps
RUN uv sync --no-dev

# copy sources
COPY . .

# Expose port for Jupyter
EXPOSE 8888

# run jupyterlab
CMD ["uv", "run", "jupyter", "lab", "--ip=0.0.0.0", "--allow-root", "--no-browser"]



