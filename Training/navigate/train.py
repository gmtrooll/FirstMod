"""Train a Navigate policy with the custom PPO or with Stable-Baselines3 PPO on the same environment and network.

    python -m navigate.train --run custom_fovea --algo custom --steps 10000000
    python -m navigate.train --run sb3_fovea --algo sb3 --steps 10000000

Writes results/training/<run>/: config.json, progress.csv (one row per PPO iteration), scenario_stats.json
(attempts and wins per scenario, to find unreachable ones) and model.pt checkpoints.
Run from the Training folder.
"""

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from navigate.env import BANDS, Curriculum, NavigateVecEnv, RewardConfig, planner_args
from navigate.model import ActorCritic, RecurrentActorCritic, action_sizes, make_encoder
from navigate.ppo import PPO, PPOConfig

RESULTS = Path(__file__).resolve().parents[2] / "results" / "training"
TRAIN_WORLDS = ["train_01", "train_02", "train_03", "train_04", "train_05", "train_06"]


class ProgressLog:
    """One CSV row per iteration, the same columns for both learners."""

    FIELDS = ["iteration", "timesteps", "seconds", "steps_per_s", "episodes", "win_rate", "death_rate", "timeout_rate", "dead_end_rate",
              "mean_return", "mean_length"] + [f"win_{b}" for b in BANDS] + ["open_bands", "pg_loss", "value_loss",
              "entropy", "approx_kl", "clip_fraction", "explained_variance", "collect_seconds", "update_seconds", "epochs"]

    def __init__(self, run_dir: Path, env: NavigateVecEnv):
        self.env = env
        self.path = run_dir / "progress.csv"
        self.file = open(self.path, "w", newline="", encoding="utf-8")
        self.writer = csv.DictWriter(self.file, fieldnames=self.FIELDS)
        self.writer.writeheader()
        self.start = time.time()
        self.iteration = 0
        self.last_steps = 0
        self.last_time = self.start

    def write(self, timesteps: int, stats: dict, episodes: list):
        self.iteration += 1
        now = time.time()
        row = {"iteration": self.iteration, "timesteps": timesteps, "seconds": round(now - self.start, 1),
               "steps_per_s": round((timesteps - self.last_steps) / max(1e-6, now - self.last_time), 1),
               "episodes": len(episodes)}
        self.last_steps, self.last_time = timesteps, now
        if episodes:
            row["win_rate"] = round(np.mean([e["win"] for e in episodes]), 4)
            row["death_rate"] = round(np.mean([e["died"] for e in episodes]), 4)
            row["timeout_rate"] = round(np.mean([e["timeout"] for e in episodes]), 4)
            row["dead_end_rate"] = round(np.mean([e.get("dead_end", False) for e in episodes]), 4)
            row["mean_return"] = round(np.mean([e["r"] for e in episodes]), 3)
            row["mean_length"] = round(np.mean([e["l"] for e in episodes]), 1)
        for band, rate in self.env.curriculum.success().items():
            row[f"win_{band}"] = None if rate is None else round(rate, 4)
        row["open_bands"] = self.env.curriculum.open
        for k in ("pg_loss", "value_loss", "entropy", "approx_kl", "clip_fraction", "explained_variance", "collect_seconds", "update_seconds", "epochs"):
            if k in stats:
                row[k] = round(float(stats[k]), 5)
        self.writer.writerow(row)
        self.file.flush()
        print(f"it {self.iteration} steps {timesteps} sps {row['steps_per_s']} win {row.get('win_rate')} "
              f"bands {row['open_bands']} {[row[f'win_{b}'] for b in BANDS]}", flush=True)


def init_from(model: nn.Module, spec: str) -> list:
    """Start from another run's weights (spec: RUN or RUN/checkpoint.pt). A parameter that grew along its dimensions (new
    observation inputs) gets the old weights in its leading part and zeros elsewhere, so the start acts as the old policy
    as long as the new inputs were appended after the old ones; the optimizer starts fresh."""
    run, _, checkpoint = spec.partition("/")
    state = torch.load(RESULTS / run / (checkpoint or "model.pt"), map_location="cpu", weights_only=False)["model"]
    copied, grown, skipped = 0, [], []
    with torch.no_grad():
        for key, v in model.state_dict().items():
            w = state.get(key)
            if w is not None and w.shape == v.shape:
                v.copy_(w)
                copied += 1
            elif w is not None and w.dim() == v.dim() and all(a <= b for a, b in zip(w.shape, v.shape)):
                v.zero_()
                v[tuple(slice(0, s) for s in w.shape)].copy_(w)
                grown.append(f"{key} {tuple(w.shape)} -> {tuple(v.shape)}")
            else:
                skipped.append(key)
    print(f"init from {spec}: {copied} tensors copied, {len(grown)} grown, {len(skipped)} left as initialised", flush=True)
    for line in grown + [f"{k} (new or reshaped)" for k in skipped]:
        print("  " + line, flush=True)
    return grown


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", required=True)
    p.add_argument("--algo", choices=["custom", "sb3"], default="custom")
    p.add_argument("--worlds", nargs="+", default=TRAIN_WORLDS)
    p.add_argument("--bots", type=int, default=32, help="bots per server")
    p.add_argument("--obs", default="grid=fovea,visibility=exposed", help="observation settings (-obs)")
    p.add_argument("--stride", type=int, default=2, help="first convolution stride (2: same quality as 1, 31%% faster; Overnight Log)")
    p.add_argument("--steps", type=int, default=10_000_000)
    p.add_argument("--n-steps", type=int, default=128)
    p.add_argument("--batch", type=int, default=4096)
    p.add_argument("--epochs", type=int, default=4)
    p.add_argument("--lr", type=float, default=2.5e-4)
    p.add_argument("--gamma", type=float, default=0.99)
    p.add_argument("--ent", type=float, default=0.01)
    p.add_argument("--bf16", action="store_true")
    p.add_argument("--overlap", action="store_true")
    p.add_argument("--micro-batch", type=int, default=0, help="gradient accumulation chunk (0 = whole minibatch)")
    p.add_argument("--recurrent", action="store_true", help="policy with memory (GRU); custom learner only")
    p.add_argument("--frame-skip", type=int, default=4, help="ticks per decision (time limits scale with it)")
    p.add_argument("--replay", type=float, default=0.0, help="share of episodes replaying hard scenarios (0 = off)")
    p.add_argument("--detour", type=float, default=0.0, help="share of episodes drawn from detour scenarios (0 = off)")
    p.add_argument("--categories", type=float, default=0.0, help="share of episodes drawn from the movement-category sets (0 = off)")
    p.add_argument("--damage-penalty", type=float, default=5.0, help="reward per full life lost (0 = off)")
    p.add_argument("--height", action="store_true", help="also train each loadout on its <world>_h<J> sets (routes needing more than 13 tiles)")
    p.add_argument("--planner-gear", action="store_true", help="planner air gap and safe fall per loadout (-plannergear; Training/loadouts.json)")
    p.add_argument("--planner-safe-ground", action="store_true", help="planner jumps only from ground the body may stand on (-plannersafeground)")
    p.add_argument("--gap", action="store_true", help="also train each loadout on its <world>_j<J>g<G> sets (routes needing more than a 5-tile air gap)")
    p.add_argument("--loadout-weights", default="", help="relative episode shares per loadout, e.g. tsunami:3,none:3 "
                   "(the others 1)")
    p.add_argument("--planner-body", action="store_true", help="planner drops keep one clear side column (-plannerbody: "
                   "the squeeze fix of Oct 20)")
    p.add_argument("--planner-lift", action="store_true", help="rising flight (lift_tiles in loadouts.json) crosses wide gaps "
                   "from higher up (-plannerlift: Oct 31, wings flew low on flat chasm routes)")
    p.add_argument("--special", type=float, default=0.0, help="share of episodes on the loadout's special routes (height, "
                   "gap, climb, hook sets) in the chosen band (ScenarioSource special; 0 = their natural share)")
    p.add_argument("--world-weights", nargs="*", default=[], help="world=name:weight,... loadout weights replacing "
                   "--loadout-weights' in that world (e.g. gym_08=flipper:20,none:1: water gear mostly in the water gym)")
    p.add_argument("--special-world", nargs="*", default=[], help="world:share pairs, a world's own special share "
                   "(e.g. gym_07:0.9: the runway gym's server mostly on its long crossings)")
    p.add_argument("--tags", action="store_true", help="route tags (navigate.route_tags): each loadout trains on every route "
                   "of the world's sets its planner ability makes routable, and its special routes are those its base (its jump, "
                   "5-tile gap, 25-tile fall) cannot route; replaces --height and --gap's per-loadout sets")
    p.add_argument("--hook", action="store_true", help="a 4th action head: the grappling hook (none or 8 aim directions)")
    p.add_argument("--dead-end", type=int, default=0, help="end an episode after this many decisions in a row where the "
                   "route field has no route to the target (-envdeadend; 0 = off)")
    p.add_argument("--init-from", default=None, help="start from another run's weights: RUN or RUN/checkpoint.pt (new inputs "
                   "must be appended after the old ones; they start with zero weights)")
    p.add_argument("--category-gear", action="store_true", help="category episodes wear a random training loadout jumping at least 13 tiles, not always the Tsunami")
    p.add_argument("--loadouts", default="tsunami", help="equipment variants, comma-separated: tsunami, none, or names from Training/loadouts.json")
    p.add_argument("--target-kl", type=float, default=0.0, help="stop an update early when the policy moves too far (0 = off)")
    p.add_argument("--physics-reward", action="store_true", help="progress reward from the physics movement graphs (option C)")
    p.add_argument("--honest", type=int, default=0, help="observed waypoints from a route field of the tiles each bot has seen, rebuilt at most every N decisions (-envhonest N; docs/Oracle Plan.md E2); 0 = the true map")
    p.add_argument("--steps-done", type=int, default=0, help="steps a resumed run already did (experiments/guard.sh): milestone "
                   "checkpoints model_<N>M.pt are named by the run's total steps")
    p.add_argument("--port", type=int, default=5600)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--checkpoint-every", type=int, default=50, help="iterations")
    args = p.parse_args()
    if args.hook and "hook=1" not in args.obs:
        args.obs += ",hook=1"  # hook loadouts share the gear features of the same body without one: the policy must see the hook

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    run_dir = RESULTS / args.run
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.json").write_text(json.dumps(vars(args), indent=2))

    env = NavigateVecEnv(args.worlds, bots_per_server=args.bots, port=args.port, obs=args.obs,
                         curriculum=Curriculum(), seed=args.seed, frame_skip=args.frame_skip, replay=args.replay, detour=args.detour, categories=args.categories,
                         reward=RewardConfig(damage=args.damage_penalty,
                                             # physics distances drop in one step when a jump lands: no 3-tile cap
                                             max_progress_per_step=60.0 if args.physics_reward else 3.0),
                         hook=args.hook, special=args.special, special_worlds={w: float(v) for w, v in (x.split(":") for x in args.special_world)}, tags=args.tags,
                         world_weights={w: {k: float(v) for k, v in (x.split(":") for x in ws.split(",") if x)} for w, ws in (y.split("=", 1) for y in args.world_weights)},
                         loadouts=args.loadouts.split(","), height=args.height, gap=args.gap, category_gear=args.category_gear,
                         loadout_weights={k: float(v) for k, v in (w.split(":") for w in args.loadout_weights.split(",") if w)} or None,
                         extra_args=planner_args(args.planner_gear, args.planner_safe_ground, args.planner_body, args.planner_lift)
                         + (["-envdeadend", str(args.dead_end)] if args.dead_end else [])
                         + (["-envhonest", str(args.honest)] if args.honest else []),
                         graph_dir=str(Path(__file__).resolve().parents[1] / "movegraphs") if args.physics_reward else None)
    log = ProgressLog(run_dir, env)
    try:
        coarse_shape = env.coarse_shape
        if args.algo == "custom":
            encoder = make_encoder(env.spec, env.fine_shape, coarse_shape, env.float_count, args.stride)
            sizes = action_sizes(args.hook)
            model = RecurrentActorCritic(encoder, sizes=sizes) if args.recurrent else ActorCritic(encoder, sizes=sizes)
            if args.init_from:
                if any(g.startswith("action_head.") for g in init_from(model, args.init_from)):
                    model.hook_prior()  # init_from zeroed the new hook outputs
            cfg = PPOConfig(n_steps=args.n_steps, batch_size=args.batch, n_epochs=args.epochs, lr=args.lr,
                            gamma=args.gamma, ent_coef=args.ent, bf16=args.bf16, overlap=args.overlap,
                            micro_batch=args.micro_batch, target_kl=args.target_kl)
            ppo = PPO(env, model, cfg)

            # milestones count the run's total steps: a resumed part (experiments/guard.sh) passes the steps already done
            milestone = [(args.steps_done // 10_000_000 + 1) * 10_000_000]

            def on_iteration(stats, episodes):
                log.write(ppo.num_timesteps, stats, episodes)
                if log.iteration % args.checkpoint_every == 0:
                    ppo.save(run_dir / "model.pt")
                if args.steps_done + ppo.num_timesteps >= milestone[0]:  # a kept copy every 10M steps, for comparisons at equal training
                    ppo.save(run_dir / f"model_{milestone[0] // 1_000_000}M.pt")
                    milestone[0] += 10_000_000

            ppo.learn(args.steps, on_iteration)
            ppo.save(run_dir / "model.pt")
        else:
            from stable_baselines3 import PPO as SB3PPO
            from stable_baselines3.common.callbacks import BaseCallback
            from navigate.model import SB3Encoder

            class LogCallback(BaseCallback):
                def __init__(self):
                    super().__init__()
                    self.episodes = []

                def _on_step(self):
                    for info in self.locals["infos"]:
                        if "episode" in info and "win" in info["episode"]:
                            self.episodes.append(info["episode"])
                    return True

                def _on_rollout_end(self):
                    stats = {k.split("/")[-1]: v for k, v in self.model.logger.name_to_value.items()}
                    stats["entropy"] = -stats.get("entropy_loss", 0.0)
                    log.write(self.num_timesteps, stats, self.episodes)
                    self.episodes = []
                    if log.iteration % args.checkpoint_every == 0:
                        self.model.save(run_dir / "sb3_model")

            policy_kwargs = dict(features_extractor_class=SB3Encoder,
                                 features_extractor_kwargs=dict(class_table=env.spec["classes"], first_stride=args.stride),
                                 net_arch=dict(pi=[256], vf=[256]), activation_fn=nn.ReLU, normalize_images=False)
            model = SB3PPO("MultiInputPolicy", env, n_steps=args.n_steps, batch_size=args.batch, n_epochs=args.epochs,
                           learning_rate=args.lr, gamma=args.gamma, ent_coef=args.ent, policy_kwargs=policy_kwargs,
                           device="cuda", seed=args.seed, verbose=0)
            model.learn(args.steps, callback=LogCallback())
            model.save(run_dir / "sb3_model")
        (run_dir / "scenario_stats.json").write_text(json.dumps(env.scenario_stats))
    finally:
        env.close()


if __name__ == "__main__":
    main()
