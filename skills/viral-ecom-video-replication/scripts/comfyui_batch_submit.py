#!/usr/bin/env python3
"""
Submit MiniMax-H3 Turbo (8-step) video & BGM batches to a ComfyUI server
(standalone or EasyColab-managed), optionally inserting jobs at the front
of the queue (--front) without disturbing existing queued tasks.

Environment variables (no secrets hardcoded):
    EASYCOLAB_GRADIO_URL  Optional EasyColab Gradio URL to resolve live ComfyUI tunnel
    COMFYUI_URL           Direct ComfyUI URL (used if EASYCOLAB_GRADIO_URL is unset)
    EASYCOLAB_USER        HTTP Basic Auth username (optional)
    EASYCOLAB_PASSWORD    HTTP Basic Auth password (optional)

Spec JSON format:
    [
      {
        "name": "shot3_rev_t1",
        "image": "/abs/path/to/end_frame.jpg",
        "width": 608,
        "height": 1056,
        "length": 41,
        "seed": 55101,
        "prompt": "..."
      }
    ]
"""

import argparse
import base64
import json
import os
import subprocess
import urllib.parse
import urllib.request
import uuid


def build_headers():
    user = os.environ.get("EASYCOLAB_USER", "")
    pw = os.environ.get("EASYCOLAB_PASSWORD", "")
    if user and pw:
        tok = base64.b64encode(f"{user}:{pw}".encode()).decode()
        return {"Authorization": f"Basic {tok}"}
    return {}


def resolve_comfy_url(hdrs: dict) -> str:
    gradio = os.environ.get("EASYCOLAB_GRADIO_URL", "").rstrip("/")
    if gradio:
        req = urllib.request.Request(f"{gradio}/minimax_api/comfyui/status", headers=hdrs)
        st = json.loads(urllib.request.urlopen(req, timeout=15).read().decode())
        url = st.get("comfyui", {}).get("public_url") or st.get("public_url")
        if url:
            return url.rstrip("/")
    direct = os.environ.get("COMFYUI_URL", "").rstrip("/")
    if not direct:
        raise RuntimeError("Set EASYCOLAB_GRADIO_URL or COMFYUI_URL in environment.")
    return direct


def upload_image(comfy_url: str, hdrs: dict, local_path: str, remote_name: str) -> str:
    boundary = "----FormBoundary" + uuid.uuid4().hex
    with open(local_path, "rb") as f:
        raw = f.read()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{remote_name}"\r\n'
        f"Content-Type: image/jpeg\r\n\r\n"
    ).encode() + raw + (
        f"\r\n--{boundary}\r\n"
        f'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
        f"--{boundary}--\r\n"
    ).encode()
    req = urllib.request.Request(
        f"{comfy_url}/upload/image",
        data=body,
        headers={**hdrs, "Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    res = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
    return res["name"]


def load_h3_template(comfy_url: str, hdrs: dict) -> dict:
    hist = json.loads(
        urllib.request.urlopen(urllib.request.Request(f"{comfy_url}/history", headers=hdrs), timeout=20).read().decode()
    )
    for pid, item in reversed(list(hist.items())):
        prompt = item.get("prompt", [])
        if len(prompt) >= 3 and isinstance(prompt[2], dict):
            wf = prompt[2]
            if any(n.get("class_type") == "MiniMaxH3ImageToVideo" for n in wf.values()):
                return wf
    raise RuntimeError("No MiniMaxH3ImageToVideo workflow found in ComfyUI /history.")


def submit_batch(spec_path: str, state_path: str, front: bool):
    hdrs = build_headers()
    comfy_url = resolve_comfy_url(hdrs)
    template = load_h3_template(comfy_url, hdrs)
    specs = json.load(open(spec_path))

    nid_h3 = next(k for k, v in template.items() if v.get("class_type") == "MiniMaxH3ImageToVideo")
    nid_seed = next(k for k, v in template.items() if "noise_seed" in v.get("inputs", {}) or "seed" in v.get("inputs", {}))
    nid_save = next(k for k, v in template.items() if "filename_prefix" in v.get("inputs", {}))

    uploaded = {}
    items = list(reversed(specs)) if front else specs
    jobs = {}
    for job in items:
        img_local = job["image"]
        if img_local not in uploaded:
            remote_name = os.path.basename(img_local)
            uploaded[img_local] = upload_image(comfy_url, hdrs, img_local, remote_name)
        wf = json.loads(json.dumps(template))
        wf["114"] = {"class_type": "LoadImage", "inputs": {"image": uploaded[img_local]}}
        wf[nid_h3]["inputs"]["first_frame"] = ["114", 0]
        wf[nid_h3]["inputs"]["prompt"] = job["prompt"]
        wf[nid_h3]["inputs"]["width"] = job.get("width", 608)
        wf[nid_h3]["inputs"]["height"] = job.get("height", 1056)
        wf[nid_h3]["inputs"]["length"] = job.get("length", 49)
        if "noise_seed" in wf[nid_seed]["inputs"]:
            wf[nid_seed]["inputs"]["noise_seed"] = job.get("seed", 42)
        else:
            wf[nid_seed]["inputs"]["seed"] = job.get("seed", 42)
        wf[nid_save]["inputs"]["filename_prefix"] = job["name"]

        payload = {"prompt": wf}
        if front:
            payload["front"] = True
        res = json.loads(
            urllib.request.urlopen(
                urllib.request.Request(
                    f"{comfy_url}/prompt",
                    data=json.dumps(payload).encode(),
                    headers={**hdrs, "Content-Type": "application/json"},
                ),
                timeout=30,
            ).read().decode()
        )
        jobs[job["name"]] = {"prompt_id": res["prompt_id"], "comfy_url": comfy_url}
        print(f"Queued {job['name']} (front={front}): {res['prompt_id']} errors={res.get('node_errors')}")

    with open(state_path, "w") as f:
        json.dump({"jobs": jobs}, f, indent=2)
    print(f"Saved batch state to {state_path}")


def download_batch(state_path: str, out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    hdrs = build_headers()
    comfy_url = resolve_comfy_url(hdrs)
    state = json.load(open(state_path))
    hist = json.loads(
        urllib.request.urlopen(urllib.request.Request(f"{comfy_url}/history", headers=hdrs), timeout=20).read().decode()
    )
    done = 0
    for name, info in state["jobs"].items():
        pid = info["prompt_id"]
        if pid not in hist:
            print(f"  {name}: PENDING/RUNNING")
            continue
        done += 1
        vinfo = None
        for out in hist[pid].get("outputs", {}).values():
            for k in ("videos", "gifs", "images"):
                if k in out and out[k]:
                    vinfo = out[k][0]
                    break
            if vinfo:
                break
        if not vinfo:
            print(f"  {name}: NO OUTPUT")
            continue
        qs = urllib.parse.urlencode(
            {"filename": vinfo["filename"], "subfolder": vinfo.get("subfolder", ""), "type": vinfo.get("type", "output")}
        )
        dst = os.path.join(out_dir, f"{name}.mp4")
        with urllib.request.urlopen(urllib.request.Request(f"{comfy_url}/view?{qs}", headers=hdrs), timeout=60) as r, open(dst, "wb") as f:
            f.write(r.read())
        sheet = os.path.join(out_dir, f"{name}_sheet.jpg")
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error", "-i", dst,
                "-vf", "fps=5,scale=270:-1,drawtext=text='%{pts\\:hms}':x=8:y=8:fontsize=20:fontcolor=yellow:box=1:boxcolor=black@0.6,tile=4x3",
                "-frames:v", "1", sheet,
            ],
            check=True,
        )
        print(f"  {name}: DOWNLOADED -> {dst} + {sheet}")
    print(f"Completed {done}/{len(state['jobs'])}")


def main():
    p = argparse.ArgumentParser(description="ComfyUI MiniMax-H3 Turbo batch helper")
    sub = p.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("submit")
    ps.add_argument("--spec", required=True, help="JSON job spec list")
    ps.add_argument("--state", required=True, help="Output state JSON path")
    ps.add_argument("--front", action="store_true", help="Insert jobs at front of queue without deleting existing jobs")

    pd = sub.add_parser("download")
    pd.add_argument("--state", required=True, help="Batch state JSON path")
    pd.add_argument("--out-dir", required=True, help="Directory to save MP4s and contact sheets")

    args = p.parse_args()
    if args.cmd == "submit":
        submit_batch(args.spec, args.state, args.front)
    else:
        download_batch(args.state, args.out_dir)


if __name__ == "__main__":
    main()
