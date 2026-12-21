"""Exercise a real loopback socket, optionally writing a temporary UI test payload."""

import json
import socket
import sys
import time
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen

import uvicorn


def main():
    data = json.loads(Path("examples/phase4-test.json").read_text())
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/api"
        server = uvicorn.Server(uvicorn.Config("backend.api:app", log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.05)

            def post(body):
                req = Request(
                    url + "/compare",
                    json.dumps(body).encode(),
                    {"Content-Type": "application/json"},
                )
                with urlopen(req, timeout=60) as r:
                    return r.read()

            print(urlopen(url + "/health", timeout=5).read())
            if "--catalog" in sys.argv:
                with urlopen(url + "/presets", timeout=10) as response:
                    Path(sys.argv[sys.argv.index("--catalog") + 1]).write_bytes(response.read())
            payload = json.loads(post(data))
            if "--example" in sys.argv:
                Path("examples/phase4-response.json").write_bytes(
                    json.dumps(
                        payload,
                        ensure_ascii=False,
                        separators=(",", ":"),
                        allow_nan=False,
                    ).encode()
                    + b"\n"
                )
            data.update(
                years=50, intervention_year=15, households=data["households"][::2]
            )
            raw = post(data)
            result = json.loads(raw)
            assert len(result["baseline"]) == 51
            assert result["baseline"][:16] == result["intervention"][:16]
            assert result["baseline"][16] != result["intervention"][16]
            if "--check-controls" in sys.argv:
                # Node 24 直接加载仓库中的 TypeScript 能力判断函数。
                import subprocess

                subprocess.run(
                    [
                        "node",
                        "--input-type=module",
                        "-e",
                        """
import {isParameterWired,readParameterCapabilities} from './frontend/src/domain/parameterCapabilities.ts';
const data=JSON.parse(await import('node:fs').then(fs=>fs.readFileSync(0,'utf8')));
for (const key of ['tax0','tax1','tax2','tax3','tax4','tax0Limit','tax1Limit','tax2Limit','tax3Limit']) {
  if (!isParameterWired(key,readParameterCapabilities(data))) throw Error(key);
}
""",
                    ],
                    input=raw,
                    check=True,
                )
                for field in ("rates", "thresholds"):
                    values = data["baseline"][field].copy()
                    values[0] *= 0.8
                    check = json.loads(
                        post(dict(data, policy={field: values}, output_level="summary"))
                    )
                    if check["baseline"][16]["tax"] == check["intervention"][16]["tax"]:
                        raise AssertionError(field)
                print("9 controls and 2 tax changes passed")
            print("HTTP comparison", len(raw), "bytes")
            if "--fixture" in sys.argv:
                Path(sys.argv[sys.argv.index("--fixture") + 1]).write_bytes(raw)
        finally:
            server.should_exit = True
            thread.join(10)


if __name__ == "__main__":
    main()
