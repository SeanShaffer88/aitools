# Synthetic source; SoftGate must never import this file.
raise RuntimeError("synthetic source must not execute")

class Widget:
    def show(self, label, *, compact=False):
        return label

def paint(label, /, *, accent=None):
    return label

def _private():
    return None

def parser_example(parser):
    parser.add_argument("--accent", "-a")
