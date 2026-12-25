"""Usage: python cli.py "Sparks from the socket in B-204" [--provider anthropic|openai|baseline]"""
import argparse
import json

from campusdesk.llm import get_llm
from campusdesk.triage import triage

p = argparse.ArgumentParser()
p.add_argument("complaint")
p.add_argument("--provider")
p.add_argument("--model")
a = p.parse_args()
print(json.dumps(triage(a.complaint, get_llm(a.provider, a.model)), indent=2))
