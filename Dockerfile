FROM ubuntu:24.04 AS build
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git cmake ninja-build g++ clang lld python3 python3-venv zlib1g-dev libzstd-dev && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/cmake-env && /opt/cmake-env/bin/pip install --no-cache-dir cmake==3.31.6
ENV PATH="/opt/cmake-env/bin:${PATH}"
WORKDIR /src
COPY LLVM_REVISION /src/LLVM_REVISION
RUN git init llvm-project && cd llvm-project && git remote add origin https://github.com/llvm/llvm-project.git && git fetch --depth=1 origin $(cat /src/LLVM_REVISION) && git checkout --detach FETCH_HEAD
RUN cmake -G Ninja -S llvm-project/llvm -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS_RELEASE="-O0 -DNDEBUG" -DCMAKE_C_FLAGS_RELEASE="-O0 -DNDEBUG" -DLLVM_ENABLE_ASSERTIONS=ON -DLLVM_ENABLE_PROJECTS=bolt -DLLVM_TARGETS_TO_BUILD=X86 -DLLVM_USE_LINKER=lld -DLLVM_PARALLEL_LINK_JOBS=1 -DLLVM_INCLUDE_TESTS=ON
ARG JOBS=2
RUN cmake --build build --target bolt --parallel ${JOBS} && mkdir -p /opt/bolt /opt/lib && cp build/lib/libbolt_rt*.a /opt/lib/ && cp build/bin/llvm-bolt /opt/bolt/llvm-bolt-stock && cp build/bin/merge-fdata /opt/bolt/
COPY patches/ /src/patches/
RUN cd llvm-project && git apply --check /src/patches/align-budget.patch && git apply /src/patches/align-budget.patch
RUN cmake --build build --target llvm-bolt --parallel ${JOBS} && cp build/bin/llvm-bolt /opt/bolt/llvm-bolt-budget

FROM ubuntu:24.04
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends clang lld python3 binutils gdb ca-certificates libzstd1 zlib1g && rm -rf /var/lib/apt/lists/*
COPY --from=build /opt/bolt /opt/bolt
COPY --from=build /opt/lib /opt/lib
ENV PATH="/opt/bolt:${PATH}"
WORKDIR /project
COPY . /project
CMD ["python3", "scripts/experiment.py", "--out", "/results"]
