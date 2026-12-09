"""Draw the Jtron deployment diagram: production (:9000) vs A2A R&D (:9001).

Same visual language as a2a_demo_arch_current.png.
Run:  python3 demo/draw_jtron_arch.py   ->  demo/a2a_jtron_arch.png
"""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Wedge

GREY = '#D9D9D9'
BLUE = '#C6DBEF'
PEACH = '#FDDFC4'
YELLOW = '#FFF2CC'
GREEN = '#D5E8D4'
EDGE = '#888888'
PROD = '#333333'
A2A = '#2B6CB0'

fig, ax = plt.subplots(figsize=(18, 10.5))
ax.set_xlim(0, 18)
ax.set_ylim(0, 10.5)
ax.axis('off')


def box(x, y, w, h, text, color, bold=False, size=10.5, dashed=False):
    ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h,
            boxstyle='round,pad=0.02,rounding_size=0.12',
            fc=color, ec=EDGE, lw=1.4, ls='--' if dashed else '-',
        )
    )
    ax.text(
        x + w / 2, y + h / 2, text, ha='center', va='center',
        fontsize=size, fontweight='bold' if bold else 'normal', linespacing=1.35,
    )


def group(x, y, w, h, label, label_y=None):
    ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h, boxstyle='square,pad=0',
            fc='none', ec='#444444', lw=1.3, ls=(0, (5, 3)),
        )
    )
    ax.text(x + w / 2, label_y if label_y else y + 0.22, label,
            ha='center', va='bottom', fontsize=11)


def arrow(p0, p1, color=PROD, both=False, label=None, lx=None, ly=None,
          lcolor=None, dashed=False, rad=0.0):
    ax.add_patch(
        FancyArrowPatch(
            p0, p1, arrowstyle='<|-|>' if both else '-|>',
            mutation_scale=15, color=color, lw=1.8,
            ls='--' if dashed else '-',
            connectionstyle=f'arc3,rad={rad}',
        )
    )
    if label:
        ax.text(lx, ly, label, ha='center', va='center', fontsize=9.5,
                color=lcolor or color, fontweight='bold',
                bbox=dict(fc='white', ec='none', pad=1.5))


def elbow(points, color, label=None, lx=None, ly=None):
    xs, ys = zip(*points[:-1])
    ax.plot(xs, ys, color=color, lw=1.8)
    arrow(points[-2], points[-1], color=color)
    if label:
        ax.text(lx, ly, label, ha='center', va='center', fontsize=9.5,
                color=color, fontweight='bold',
                bbox=dict(fc='white', ec='none', pad=1.5))


# Title
ax.text(9, 10.05, 'Jtron Maintenance — Production (:9000) and A2A R&D (:9001)',
        ha='center', va='center', fontsize=17, fontweight='bold')

# User + browser
ax.add_patch(Circle((0.75, 5.75), 0.28, fc='#BBBBBB', ec=EDGE))
ax.add_patch(Wedge((0.75, 5.1), 0.48, 0, 180, fc='#BBBBBB', ec=EDGE))
ax.text(0.75, 4.75, 'Engineer\n192.168.2.x', ha='center', va='top',
        fontsize=10, fontweight='bold')
box(1.65, 5.0, 1.4, 1.0, 'Web\nBrowser', GREY, size=11)
arrow((1.25, 5.5), (1.62, 5.5))

# --- jtron server --------------------------------------------------------
group(3.5, 0.55, 9.3, 9.0, '', label_y=None)
ax.text(8.15, 9.22, 'jtron server · 192.168.3.56 (jtron-nuc-13-pro)',
        ha='center', va='center', fontsize=11.5, fontweight='bold')

# Production lane
box(8.6, 7.0, 3.6, 1.55,
    'Jtron Maintenance RAG backend\nFastAPI + React SPA\n:9000  HTTPS · docker',
    BLUE, bold=True, size=10.5)
box(8.85, 5.05, 3.1, 1.15,
    'PostgreSQL 16\nusers · sessions\nmessages · citations',
    GREY, size=9.5)
arrow((10.4, 6.97), (10.4, 6.23), both=True)

# A2A lane: host UI
group(3.8, 0.85, 4.25, 5.05, '')
ax.text(5.92, 1.08, 'A2A Host UI · :9001 · systemd a2a-host-ui',
        ha='center', va='center', fontsize=10)
box(4.05, 4.45, 3.75, 1.1,
    'Sign-in gate  /login\n(checks backend /auth/me)', GREY, size=9.8)
box(4.05, 3.05, 1.75, 1.05, 'Front-end\n(mesop)', GREY, size=10.5)
box(6.05, 2.75, 1.75, 1.35, 'Host Agent\nADK (open-source,\nruns locally)\n+ LiteLLM',
    BLUE, bold=True, size=8.5)
box(4.05, 1.45, 3.75, 0.95, 'Remote Agent (A2A Client)\nauto-registers 127.0.0.1:9002',
    BLUE, size=9.8)
arrow((4.92, 4.42), (4.92, 4.13))
arrow((5.83, 3.57), (6.02, 3.57))
arrow((6.92, 2.72), (6.92, 2.43))

# A2A lane: KM agent
group(8.45, 1.1, 4.05, 2.6, '')
ax.text(10.47, 1.32, 'loopback only · systemd jtron-km-a2a',
        ha='center', va='center', fontsize=10)
box(8.65, 1.7, 0.95, 1.8, 'A2A\nServer', YELLOW, size=10)
box(9.8, 1.7, 2.5, 1.8, 'Jtron KM Agent\n:9002\n(127.0.0.1)',
    GREEN, bold=True, size=11)
arrow((7.83, 1.92), (8.62, 1.92), color=A2A, both=True)
ax.text(8.5, 3.92, '⇄ A2A  (JSON-RPC, streaming)', ha='left', va='center',
        fontsize=9.5, color=A2A, fontweight='bold')

# KM agent -> backend
arrow((12.1, 3.53), (12.1, 6.97), color=A2A)
ax.text(12.0, 4.55, 'HTTPS  /auth/login · /sessions\n/messages (SSE)\nas a2a-km-agent@jtron.ai',
        ha='right', va='center', fontsize=8.8, color=A2A,
        bbox=dict(fc='white', ec='none', pad=1.5))

# Browser -> production / A2A
elbow([(2.35, 6.03), (2.35, 7.78), (8.57, 7.78)], PROD,
      label='HTTPS :9000  (current users)', lx=5.3, ly=8.05)
arrow((3.08, 5.25), (4.02, 5.25), color=A2A)
ax.text(3.2, 4.72, 'HTTP :9001\n(R&D)', ha='center', va='center', fontsize=9.5,
        color=A2A, fontweight='bold')

# --- DGX Spark -----------------------------------------------------------
group(13.3, 0.55, 4.4, 9.0, '')
ax.text(15.5, 9.22, 'DGX Spark · 192.168.3.53', ha='center', va='center',
        fontsize=11.5, fontweight='bold')
box(13.6, 6.85, 3.8, 1.85,
    'KM RAG service\nretrieval over maintenance docs\n(SD_HW_Maintenance_*.pdf, …)',
    GREEN, bold=False, size=10)
box(13.6, 2.2, 3.8, 2.0,
    'vLLM  :8000  (OpenAI-compatible)\nQwen3-VL-30B-A3B-Instruct-FP8\ntool calling: hermes',
    PEACH, size=10)
arrow((12.23, 7.78), (13.57, 7.78), color=PROD,
      label='WebSocket', lx=12.9, ly=8.05)
arrow((15.5, 6.82), (15.5, 4.23), color=PROD,
      label='generation', lx=15.5, ly=5.5)

# Host agent -> vLLM (routing LLM)
elbow([(7.83, 3.2), (8.25, 3.2), (8.25, 0.75), (13.0, 0.75), (13.0, 2.6),
       (13.57, 2.6)], A2A,
      label='LiteLLM → OpenAI API (picks which agent answers)',
      lx=10.6, ly=0.75)

# Legend
ax.plot([0.3, 0.75], [0.32, 0.32], color=PROD, lw=2.5)
ax.text(0.82, 0.32, 'production path (:9000)', ha='left', va='center', fontsize=9.5, color='#444444')
ax.plot([3.2, 3.65], [0.32, 0.32], color=A2A, lw=2.5)
ax.text(3.72, 0.32, 'A2A R&D path (:9001)', ha='left', va='center', fontsize=9.5, color='#444444')
ax.text(6.0, 0.32,
        'Router allow-list from 192.168.2.0/24: 22, 80, 443, 8002, 9000, 9001  →  '
        'KM agent :9002 stays loopback-only',
        ha='left', va='center', fontsize=9.5, color='#444444')
ax.text(0.3, 0.05,
        'Both paths share the same backend, PostgreSQL and DGX knowledge base.  '
        ':9001 conversations are saved under a2a-km-agent@jtron.ai until per-user '
        'attribution (Phase 2).',
        ha='left', va='center', fontsize=9.5, color='#444444')

ax.text(0.3, -0.22,
        'No Google API is used: ADK is an open-source library running on the jtron server, '
        'and the host agent\'s LLM is the local vLLM on the DGX (no GOOGLE_API_KEY set).',
        ha='left', va='center', fontsize=9.5, color='#444444')

out = Path(__file__).with_name('a2a_jtron_arch.png')
fig.savefig(out, dpi=110, bbox_inches='tight', facecolor='white')
print(out)
