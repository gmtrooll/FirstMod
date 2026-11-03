"""Single-bot task driver (docs/Controller Plan.md): one server in task mode (-envtask, protocol v3), one bot, one
long task. Unlike NavigateVecEnv there are no scenario resets and no curriculum: the controller decides what the bot
does next.

- Idle decisions (macro time): the current scenario is an idle one (target x = -2, one decision long), so every
  decision ends it and the queued next one starts; the driver queues its next scenario every decision.
- goto(x, y): the next scenario becomes a target (StartX = -1: from where the bot is); the Navigate policy acts until
  the episode ends (win, death, timeout); the result goes back to the caller.
- Macros act through the same command: movement, use, hotbar slot, aim tile (protocol v3).
- Bridge commands (craft, inventory, select, recipes) go to the same server between decisions (it pumps them while it
  waits for the next command).

    env = TaskEnv("dev_01", obs=config["obs"], extra_args=planner_args(...) + ["-envhonest", "8"])
    env.goto(x, y, policy)            # -> {"result": "reached" | "died" | "timed out", "decisions": n}
    env.step(h=2, use=1, aim=(x, y))  # one idle decision
"""

import json
import socket
import struct
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402

from navigate.env import DONE, LOADOUT_TABLE, MAGIC, _recv_exact  # noqa: E402

IDLE = -2                     # NavigateEnv.IdleTarget
WIN, DIED, TIMEOUT = 2, 4, 8  # step flags (NavigateEnv)
NEW_EPISODE = 16
COMMAND = np.dtype([("a", np.uint8, (4,)), ("t", np.uint8, (4,)), ("aim", "<i4", (2,)), ("s", "<i4", (6,))])  # v3


class TaskEnv:
    def __init__(self, world: str, obs: str, port: int = 5810, bridge_port: int = 7995, extra_args=None,
                 fidelity: str = "", frame_skip: int = 4, loadout: int = 0, launch_timeout: float = 300):
        self.games = GameManager()
        self.name = f"task{port}_{world}"
        self.frame_skip = frame_skip
        self.loadout = loadout
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", port))
        listener.listen(1)
        listener.settimeout(launch_timeout)
        args = ["-env", str(port), "-envtask", "-frameskip", str(frame_skip), "-obs", obs]
        if fidelity:
            args += ["-fidelity", fidelity]
        if LOADOUT_TABLE.exists():
            args += ["-envloadouts", str(LOADOUT_TABLE)]
        args += list(extra_args or [])
        self.games.launch("server", world=world, bots=1, name=self.name, bridge_port=bridge_port, extra_args=args, wait=False)
        try:
            conn, _ = listener.accept()
        finally:
            listener.close()
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.settimeout(None)
        self.sock = conn
        head = bytearray(24)
        _recv_exact(conn, memoryview(head), 24)
        magic, version, bots, fs, obs_bytes, spec_len = struct.unpack("<Iiiiii", head)
        if magic != MAGIC or version != 3 or bots != 1:
            raise ConnectionError(f"expected a task-mode server (protocol 3, 1 bot): magic {magic:#x}, version {version}, bots {bots}")
        spec_buf = bytearray(spec_len)
        _recv_exact(conn, memoryview(spec_buf), spec_len)
        self.server_spec = json.loads(spec_buf.decode("utf-8"))
        self.spec = self.server_spec["observation"]
        layout = self.spec["layout"]
        self.fine_shape = (4, layout["fine"]["h"], layout["fine"]["w"])
        self.coarse_shape = (4, layout["coarse"]["h"], layout["coarse"]["w"]) if layout["coarse"] else None
        self.float_count = layout["floats"]["count"]
        self.obs_bytes = layout["total_bytes"]
        self.num_envs = 1
        self.names = self.spec["self_names"] + self.spec["capability_names"] + self.spec["goal_names"]
        # the first scenario and the queued one: both idle
        conn.sendall(self._scenario(self._idle()) + self._scenario(self._idle()))
        self.obs, self.flags, self.dist = self._read_step()
        self.decisions = 0

    # ---------- protocol ----------

    def _idle(self):
        return (-1, -1, IDLE, IDLE, 1, self.loadout)  # one decision long: the next queued scenario starts after it

    def _scenario(self, s) -> bytes:
        return struct.pack("<6i", *s)

    def _decode(self, raw: memoryview) -> dict:
        fine_n = self.fine_shape[0] * self.fine_shape[1] * self.fine_shape[2]
        out = {"fine": np.frombuffer(raw, np.uint8, fine_n, 0).reshape(self.fine_shape[1], self.fine_shape[2], 4).transpose(2, 0, 1)[None].copy()}
        o = fine_n
        if self.coarse_shape:
            coarse_n = self.coarse_shape[0] * self.coarse_shape[1] * self.coarse_shape[2]
            out["coarse"] = np.frombuffer(raw, np.uint8, coarse_n, o).reshape(self.coarse_shape[1], self.coarse_shape[2], 4).transpose(2, 0, 1)[None].copy()
            o += coarse_n
        out["vec"] = np.frombuffer(raw, np.float32, self.float_count, o)[None].copy()
        return out

    def _read_step(self):
        buf = bytearray(4 + 5 + self.obs_bytes)
        _recv_exact(self.sock, memoryview(buf), len(buf))
        flags = buf[4]
        dist = struct.unpack_from("<f", buf, 5)[0]
        obs = self._decode(memoryview(buf)[9:])
        if flags & DONE:  # the terminal observation of the ended episode follows (not needed here)
            tail = bytearray(4 + self.obs_bytes)
            _recv_exact(self.sock, memoryview(tail), len(tail))
        return obs, flags, dist

    def step(self, h=1, v=1, jump=0, hook=0, use=0, slot=255, aim=(-1, -1), next_scenario=None):
        """One decision. Returns (obs, flags, path distance). next_scenario: queued for when the current one ends
        (idle by default)."""
        cmd = np.zeros(1, COMMAND)
        cmd["a"][0] = (h, v, int(jump) | (int(hook) << 1), 1)
        cmd["t"][0] = (int(use), slot, 0, 0)
        cmd["aim"][0] = aim
        cmd["s"][0] = next_scenario or self._idle()
        self.sock.sendall(cmd.tobytes())
        self.obs, self.flags, self.dist = self._read_step()
        self.decisions += 1
        return self.obs, self.flags, self.dist

    # ---------- skills ----------

    def goto(self, x: int, y: int, policy, max_decisions: int = 600) -> dict:
        """Navigate to the feet cell (x, y) with the policy. The goto starts after the current idle decision."""
        target = (-1, -1, x, y, max_decisions, self.loadout)
        self.step(next_scenario=target)  # the idle decision ends; the goto starts on the server
        if hasattr(policy, "observe"):
            policy.observe([True])
        n = 0
        while True:
            a = np.asarray(policy(self.obs))[0]
            self.step(int(a[0]), int(a[1]), int(a[2]), int(a[3]) if len(a) > 3 else 0)
            n += 1
            if hasattr(policy, "observe"):
                policy.observe([bool(self.flags & DONE)])
            if self.flags & DONE:
                result = "reached" if self.flags & WIN else "died" if self.flags & DIED else "timed out"
                return {"result": result, "decisions": n, "distance_left": self.dist}

    def bridge(self, cmd: str, **args):
        return self.games.call(self.name, cmd, timeout=60, **args)

    def feature(self, name: str) -> float:
        return float(self.obs["vec"][0, self.names.index(name)])

    def close(self):
        try:
            self.sock.close()
        finally:
            self.games.stop(self.name)
