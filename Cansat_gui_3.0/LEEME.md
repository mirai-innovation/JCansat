# J-CANSAT Ground Station 3.1

Estación terrena con mapa fijo en Valle de Bravo, gráficas de magnetómetro,
acelerómetro y giroscopio, y lecturas de temperatura, presión, altitud y batería.

## Windows
1. Instala Python 3.11–3.13 desde python.org (marca "Add python.exe to PATH").
2. Abre una terminal en esta carpeta y ejecuta:
       py -m pip install -r requirements.txt
       py mainwindow.py
   (o doble clic en `iniciar_windows.bat`)
3. Si el puerto COM no aparece, instala el driver CH34x (Cansat_arduino/CH34x_Install_Windows_v3_4.zip).

## Mac
1. Usa Python de python.org (trae Tkinter). Si usas Homebrew: `brew install python-tk`.
2. En Terminal, dentro de esta carpeta:
       python3 -m venv .venv && source .venv/bin/activate
       pip install -r requirements.txt
       python mainwindow.py
3. El puerto del CanSat aparece como /dev/cu.usbserial-XXXX o /dev/cu.wchusbserialXXXX.

## Uso
- "Iniciar Simulación" genera datos falsos para probar sin CanSat.
- "Actualizar" → elige puerto → "Conectar" (115200 baud).
- Esc o "Salir" cierra la aplicación.
- El mapa necesita internet (mosaicos de OpenStreetMap).
