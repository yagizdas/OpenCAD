"""MCPB entry point, also runnable with a host-managed Python environment."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/"src"))
from insaat_autocad_mcp.server import main  # noqa: E402

if __name__=="__main__":
    main()
