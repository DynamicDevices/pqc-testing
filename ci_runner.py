#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Bind CI to the registered DD organisation runner. Assisted-by: Briar."""
import json
import os
import platform
import sys
import urllib.request


def check_assignment(jobs, name):
    matches = [job for job in jobs if job.get("name") == name and job.get("status") == "in_progress"]
    if len(matches) != 1 or tuple(matches[0].get(field) for field in
                                 ("runner_id", "runner_name", "runner_group_id")) != (
                                     139, "dd-esl-proxmox", 1):
        # Safe diagnostics only: never print the token or request headers.
        observed = [{field: job.get(field) for field in
                     ('id', 'name', 'status', 'runner_id', 'runner_name', 'runner_group_id')}
                    for job in jobs if job.get('name') == name]
        raise RuntimeError("Wrong or unverified organisation runner assignment: " + json.dumps(observed))


def main(name):
    if (os.environ.get("GITHUB_ACTIONS") != "true" or
            os.environ.get("GITHUB_REPOSITORY") != "DynamicDevices/pqc-testing" or
            os.environ.get("RUNNER_NAME") != "dd-esl-proxmox" or
            platform.machine() != "x86_64" or os.getuid() == 0):
        raise RuntimeError("Requires the existing non-root DD organisation runner")
    run = os.environ.get("GITHUB_RUN_ID", "")
    token = os.environ.get("GH_TOKEN")
    if not run.isdigit() or not token:
        raise RuntimeError("Missing authenticated job binding")
    url = f"https://api.github.com/repos/DynamicDevices/pqc-testing/actions/runs/{run}/jobs?filter=latest&per_page=100"
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token,
                                                  "Accept": "application/vnd.github+json",
                                                  "Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=20) as response:
        jobs = json.load(response)["jobs"]
    check_assignment(jobs, name)
    print("Verified organisation runner139 dd-esl-proxmox, group1")


if __name__ == "__main__":
    main(sys.argv[1])
