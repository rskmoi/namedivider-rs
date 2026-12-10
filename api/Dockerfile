# Build stage: compile the API binary.
#
# family_names.txt must exist at namedivider-rs/src/assets/ before building
# (restored from secrets in CI, or placed there locally). It is embedded into
# the binary at compile time via rust-embed and is never copied into the
# final image.
FROM rust:1.89-slim AS builder
WORKDIR /work
COPY . .
RUN cargo build --release -p api

# Runtime stage: the binary only, no source and no data files.
FROM debian:bookworm-slim
RUN useradd --system --no-create-home api
COPY --from=builder /work/target/release/api /usr/local/bin/api
USER api
EXPOSE 8000
CMD ["api"]
