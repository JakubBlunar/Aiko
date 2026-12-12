"""Run a fictional trial against a verified local model and disposable storage."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from scripts import companion_pattern_replay as cp
from scripts.live_scenarios import require_local_model


def run(trial, *, embedding=False):
    parser = argparse.ArgumentParser(description=trial.__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--seed", type=int, default=71)
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    moment = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)
    with (requests.Session() as session, TemporaryDirectory(dir=scratch) as tmp,
          patch.dict(os.environ, {"AIKO_USER_CONFIG": str(Path(tmp) / "user.json")}),
          timephrase.scoped_now(lambda: moment)):
        session.trust_env = False
        require_local_model(session, cp.BASE, args.model)
        client = cp.ReplayModel(session, args.model, args.seed)
        embeddings = None
        if embedding:
            name = "qwen3-embedding:0.6b"
            require_local_model(session, cp.BASE, name)
            embeddings = cp.LocalEmbeddings(session, name)
        trial(Path(tmp), client, args, embeddings)
