FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Copy project files
COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/

# Install package
RUN uv pip install --system --no-cache .

# Create non-root user and persistent data volume for handle store
RUN useradd -m -u 1000 patchfort && \
    mkdir -p /data && \
    chown -R patchfort:patchfort /app /data

# Switch to non-root user
USER patchfort

VOLUME ["/data"]

# Expose HTTP port (if using HTTP transport)
EXPOSE 8080

# Default command (stdio mode)
CMD ["patchfort"]
