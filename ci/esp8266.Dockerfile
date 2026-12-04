# SPDX-License-Identifier: MIT
# Legacy SDK tooling, isolated from the runner OS and never shipped on-device.
FROM ubuntu:20.04@sha256:c664f8f86ed5a386b0a340d981b8f81714e21a8b9c73f658c4bea56aa179d54a
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git make gcc g++ libncurses5 flex bison gperf \
    python3 python3-pip python-is-python3 cmake ninja-build xz-utils \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m pip install --no-cache-dir \
    setuptools==57.5.0 click==7.1.2 pyserial==3.5 future==0.18.3 \
    cryptography==3.4.8 pyparsing==2.3.1 pyelftools==0.29
WORKDIR /work
