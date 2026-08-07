#!/usr/bin/env bash
# Inicia o widget Suy Conky: conky (fica oculto) + daemon de controle (Ctrl+Shift+L mostra, ESC esconde).
BASE=/home/suy/Desktop/ai-projects/suy-conky

# Garante que o widget não esteja duplicado.
pkill -f "$BASE/conky.conf" 2>/dev/null
pkill -f "python3 $BASE/suy-conky-control.py" 2>/dev/null
sleep 0.5

# Sobe o widget (conky) e o daemon de controle, desanexando em sessão nova.
# A janela fica oculta; Ctrl+Shift+L (ou suy-conky-control.py show) a mostra.
nohup setsid conky -c "$BASE/conky.conf" </dev/null >/dev/null 2>&1 &
setsid -f python3 "$BASE/suy-conky-control.py" </dev/null >/dev/null 2>&1 &