# suy-conky

Fork pessoal do Conky para monitorar todas as GPUs do sistema no widget desktop, no estilo One Dark do `conky.conf` original.

## O que faz

Substitui o bloco GPU **hardcoded** (só RX 5500M) do widget por um gateway dinâmico que descobre **todas** as GPUs via sysfs e exibe uso + temperatura para cada uma.

| GPU | Driver | Uso | Temp |
|---|---|---|---|
| AMD Radeon RX 5500M | `amdgpu` | `gpu_busy_percent` | hwmon `amdgpu` |
| Intel UHD Graphics 630 | `i915` | freq. relativa (`rps_cur/rps_max`) | fallback `coretemp` |

## Arquivos

- `gpus.py` — Python stdlib (somente leitura, sem sudo) que gera o markup Conky.
- `test_gpus.py` — bateria de testes com fixtures de sysfs em `/tmp/opencode/suy-conky-fake/`.

## Uso

```bash
python3 gpus.py                 # markup real das GPUs
python3 test_gpus.py            # 3/3 baterias
```

## Integração

`~/.config/conky/conky.conf` chama o script:

```lua
${execp python3 /home/suy/Desktop/ai-projects/suy-conky/gpus.py}
```

Sem alterações em `/boot`, `/etc/fstab` ou EFI. Rollback: remover essa linha do `conky.conf` e apagar a pasta do projeto.

## Testes

```
python3 test_gpus.py
```

Fixtures simulam cards `card1` (i915) e `card2` (amdgpu) + hwmon coretemp; não tocam no sysfs real. Cobrem: descoberta, uso Intel por freq, temp Intel via fallback coretemp, uso/temp AMD via hwmon, e caso sem nenhuma GPU.

Ver documentação completa em `/home/suy/Desktop/ai-chats/suy-conky.md`.
