"""Three synthetic storms with a known answer. Runs in about one minute and needs no radar data."""
import tempfile
from pathlib import Path

from mcp_radar import ferramentas as tools
from mcp_radar import sintetico as syn

GRID = dict(nb=70, passo_r=1.0, elevacoes=(0.5, 1.3, 2.4, 4.0, 6.4, 10.0, 19.5))


def case(title, z, v, x, y, **k):
    folder = Path(tempfile.mkdtemp())
    syn.gravar_cenario(folder / "vol", z, v, **GRID, **k)
    event = syn.arquivo_evento(folder, (x, y), 8)
    shear = tools.cisalhamento_azimutal(event, "12:12", raio_km=4, alcance_km=70.0)
    cols = tools.colunas_de_giro(event, "12:12", alcance_km=70.0)["colunas"]
    print(f"\n{title}")
    for name, key in (("0-2 km", "camada_0_2_km"), ("3-6 km", "camada_3_6_km")):
        c = shear[key]
        if c["amostrada"]:
            print(f"  shear {name}: {1e3 * c['max_s']:5.1f}e-3 s-1, without folding seams {1e3 * (c['max_sem_emendas_s'] or 0):5.1f}e-3 s-1")
        else:
            print(f"  shear {name}: not sampled at this range (not the same as absent)")
    print(f"  rotation columns: {len(cols)}; persistent: {sum(c['persistente'] for c in cols)}")


if __name__ == "__main__":
    case("1. Deep vortex that lasts (expected: one persistent column)",
         syn.chuva_com_celula(-34, 20, fundo=20), syn.vento_com_vortice(2, 0, vmax=50, raio_km=1.5, x0=-34, y0=20), -19.6, 20, vn=60.0)
    case("2. Uniform 40 m/s wind, folded at 31 m/s (expected: no rotation)",
         syn.chuva_com_celula(-30, 0), syn.vento_com_vortice(40, 0), -25, 5)
    case("3. Storm 5 km from the radar (expected: 3-6 km not sampled)",
         syn.chuva_com_celula(5, 0, u=0), syn.vento_com_vortice(5, 0), 5, 0)
