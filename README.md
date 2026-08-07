# suy-conky

Fork pessoal do Conky para monitorar todas as GPUs do sistema como um **widget toggle** (Ctrl+Shift+L mostra, ESC esconde), no estilo One Dark dos widgets `Suy Logs`/`Suy Monitor`. O topo do widget exibe o título **Suy Conky**.

## O que faz

Exibe CPU/MEM/SWP, **todas** as GPUs (descoberta dinâmica via sysfs), DISK, bateria `BAT0` e NET em um painel **centralizado** que abre sob demanda — não fica fixo no desktop.

| GPU | Driver | Uso | Temp |
|---|---|---|---|
| AMD Radeon RX 5500M | `amdgpu` | `gpu_busy_percent` | hwmon `amdgpu` |
| Intel UHD Graphics 630 | `i915` | freq. relativa (`rps_cur/rps_max`) | fallback `coretemp` |

## Arquivos

- `gpus.py` — Python stdlib (somente leitura, sem sudo) que gera o markup Conky das GPUs.
- `test_gpus.py` — bateria de testes com fixtures de sysfs em `/tmp/opencode/suy-conky-fake/`.
- `conky.conf` — config do widget toggle (janela `normal`, centralizada, título **Suy Conky**).
- `suy-conky-control.py` — daemon X11: `toggle`/`show`/`hide` via socket + captura de **ESC**.
- `start-suy-conky.sh` — sobe o conky (oculto) + daemon de controle.
- `suy-conky-icon.svg` — ícone do app (256 px).

## Uso

```bash
python3 gpus.py                 # markup real das GPUs
python3 test_gpus.py            # bateria de testes
bash start-suy-conky.sh         # sobe widget oculto + daemon
python3 suy-conky-control.py toggle   # alterna visibilidade
```

- **Ctrl+Shift+L** (keybinding GNOME) — mostra/esconde o widget.
- **ESC** — esconde (capturado apenas enquanto visível).
- Launcher na área de trabalho: `Suy Conky.desktop` (chama `suy-conky-control.py show`).
- O daemon é **auto-curativo**: se o conky não estiver no ar, ele sobe o widget antes de aplicar o comando (nenhum `toggle`/`show` fica mudo).

## Integração

O conky roda sempre (daemon). A janela X é mapeada/desmapeada via `XMapWindow`/`XUnmapWindow` (operação leve, sem reiniciar o conky). O markup das GPUs é consumido em `conky.conf`:

```lua
${execpi 5 python3 /home/suy/Desktop/ai-projects/suy-conky/gpus.py}
```

`execpi 5` re-executa o script a cada `5 × update_interval` (10 s no config), reduzindo o custo de CPU do bloco para ~0,3%.

Sem alterações em `/boot`, `/etc/fstab` ou EFI. Rollback: `pkill -f suy-conky` + remover `suy-conky.desktop` da área, o autostart `~/.config/autostart/suy-conky.desktop` e o keybinding GNOME `suy-conky/`.

## Testes

```
python3 test_gpus.py
```

Fixtures simulam cards `card1` (i915) e `card2` (amdgpu) + hwmon coretemp; não tocam no sysfs real. Cobrem: descoberta, uso Intel por freq, temp Intel via fallback coretemp, uso/temp AMD via hwmon, e caso sem nenhuma GPU.

Ver documentação completa em `/home/suy/Desktop/ai-chats/suy-conky.md`.
