# Lightweight native python3.11
FROM python:3.11-slim

# Ignore interactive prompts
ENV DEBIAN_FRONTEND=noninteractive

# Set variables for build
ENV LC_ALL=C.UTF-8
ENV LANG=C.UTF-8
ENV LANGUAGE=C.UTF-8
ENV MPLCONFIGDIR=/tmp/
ENV FONTCONFIG_PATH=/tmp/

# Set working directory
WORKDIR /app

# Linux deps for MaskHub App and AWS deps
RUN apt-get update && apt-get install -y \
    graphviz \
    graphviz-dev \
    postgresql \
    libpq-dev \
    libcairo2-dev \
    libjpeg-dev \
    libgif-dev \
    awscli \
    freetds-dev \
    g++ \
    make \
    cmake \
    unzip \
    zip \
    libcurl4-openssl-dev \
    ssl-cert \
    python3 \
    python3-pip && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Copy application code into the container
COPY . ./

# Install all dependencies
RUN pip install --upgrade uv pip && \
    uv pip install .'[docs, mes, prod]' --system

# Update schema diagram and build documentation
RUN mh update-schema-diagram doc/images/schema.svg && \
    make html -C doc

# Expose Maskhub port
EXPOSE 5000/tcp

# Run the service with gunicorn
ENTRYPOINT ["/bin/bash"]
CMD ["-c", "gunicorn -c ./maskhub/core/configs/gunicorn.conf.py 'maskhub:create_app()'"]
