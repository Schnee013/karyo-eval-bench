FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    KARYO_BENCH_OFFLINE=1

WORKDIR /bench
COPY karyo_eval_bench karyo_eval_bench
COPY schemas schemas
COPY manifests manifests
COPY baselines baselines
USER 65532:65532

ENTRYPOINT ["python3", "-m", "karyo_eval_bench"]
CMD ["--verify-all"]
