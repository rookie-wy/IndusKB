#!/bin/bash
export PYTHONPATH=src
uvicorn ikb.main:app --reload --host 0.0.0.0 --port 8000