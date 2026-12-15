"""
J-CANSAT Ground Station - GUI 3.1 (Mirai Innovation)

Formato de datos esperado por serial (115200 baud), una línea CSV por lectura,
igual que Cansat_arduino2.0.ino:
    magX,magY,magZ, gyroX,gyroY,gyroZ, accX,accY,accZ, presion,temp,altitud, lat,lon, bateria

Cambios v3.1:
- Mapa: tkintermapview >= 1.32 con User-Agent propio (OpenStreetMap bloquea
  con 403 a la versión 1.29 y su User-Agent genérico).
- Mapa fijo en Valle de Bravo con marcador (no sigue al GPS).
- Corrige gráficas: datos[3:6] = giroscopio, datos[6:9] = acelerómetro.
- Unidades correctas (hPa, °C, m, %).
- Toda la interfaz se escala a la resolución de pantalla (Windows y Mac).
- El hilo serial ya no toca la interfaz directamente (Tkinter no es thread-safe).
- Rutas de imágenes relativas al script (se puede ejecutar desde cualquier carpeta).
"""

import io
import os
import queue
import random
import threading
import tkinter as tk
from tkinter import ttk

import matplotlib.figure as mpl_fig
import serial
import serial.tools.list_ports
from matplotlib.backends.backend_agg import FigureCanvasAgg
from PIL import Image, ImageTk
from tkintermapview import TkinterMapView

APP_NAME = "JCansat-GroundStation/3.1 (Mirai Innovation)"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BAUDRATE = 115200

# Posición FIJA del mapa: Valle de Bravo (la misma que usaba CANSATANUIES).
LAT_FIJA = 19.16018
LON_FIJA = -100.13440
ZOOM_FIJO = 15

# Coordenadas de diseño: el fondo by.png es 3840x2160 y todo se coloca
# sobre esa referencia y luego se escala a la pantalla real.
RES_DISENO = (3840, 2160)

# -------------------------------------------------------------------------------
# Estado global
# -------------------------------------------------------------------------------
ser = None
hilo_serial_activo = False
modo_simulacion = False
cola_datos = queue.Queue()          # líneas parseadas (listas de floats) del hilo serial
sim_t = 0.0

HIST = 20
mag_hist = ([], [], [])
gyro_hist = ([], [], [])
acc_hist = ([], [], [])


# -------------------------------------------------------------------------------
# Utilidades de escala
# -------------------------------------------------------------------------------
def esc(x, y, w, h):
    """Convierte coordenadas de diseño (4K) a la pantalla actual."""
    px = screen_width / RES_DISENO[0]
    py = screen_height / RES_DISENO[1]
    return int(x * px), int(y * py), max(1, int(w * px)), max(1, int(h * py))


def fuente(tam_4k):
    """Tamaño de fuente proporcional a la pantalla (tam_4k es el tamaño en 4K)."""
    return max(8, int(tam_4k * screen_height / RES_DISENO[1]))


# -------------------------------------------------------------------------------
# Puerto serial
# -------------------------------------------------------------------------------
def listar_puertos():
    return [p.device for p in serial.tools.list_ports.comports()]


def actualizar_puertos():
    puertos = listar_puertos()
    combobox_puertos["values"] = puertos
    if puertos:
        combobox_puertos.set(puertos[0])
    else:
        combobox_puertos.set("")


def mostrar_aviso(texto, ms=2500):
    v = tk.Toplevel(root)
    v.title("J-CANSAT")
    v.geometry("320x100")
    v.attributes("-topmost", True)
    tk.Label(v, text=texto, font=("Helvetica", 14)).pack(expand=True, padx=10, pady=10)
    v.after(ms, v.destroy)


def conectar():
    global ser, hilo_serial_activo
    puerto = combobox_puertos.get()
    if not puerto:
        mostrar_aviso("Selecciona un puerto")
        return
    if modo_simulacion:
        detener_simulacion()
    try:
        ser = serial.Serial(puerto, BAUDRATE, timeout=1)
    except Exception as e:
        print(f"Error al conectar al puerto {puerto}: {e}")
        mostrar_aviso(f"No se pudo abrir {puerto}")
        return

    mostrar_aviso("¡Conexión exitosa!")
    btn_conectar.config(text="Desconectar", command=desconectar)
    hilo_serial_activo = True
    threading.Thread(target=leer_puerto_serie, daemon=True).start()


def desconectar():
    global ser, hilo_serial_activo
    hilo_serial_activo = False
    try:
        if ser and ser.is_open:
            ser.close()
    except Exception as e:
        print(f"Error al desconectar: {e}")
    ser = None
    btn_conectar.config(text="Conectar", command=conectar)


def leer_puerto_serie():
    """Corre en un hilo aparte: sólo lee y parsea, nunca toca widgets."""
    while hilo_serial_activo and ser is not None:
        try:
            linea = ser.readline().decode("utf-8", errors="ignore").strip()
        except Exception as e:
            if hilo_serial_activo:  # si no, es que el usuario desconectó
                print(f"Error leyendo serial: {e}")
            break
        if not linea:
            continue
        partes = linea.split(",")
        if len(partes) < 15:
            continue  # mensajes de arranque del Arduino, líneas cortadas, etc.
        try:
            cola_datos.put([float(p) for p in partes[:15]])
        except ValueError:
            continue
    if hilo_serial_activo:
        try:
            root.after(0, desconectar_si_se_cayo)
        except RuntimeError:
            pass  # la ventana ya se cerró


def desconectar_si_se_cayo():
    if hilo_serial_activo:
        desconectar()
        mostrar_aviso("Se perdió la conexión")


# -------------------------------------------------------------------------------
# Simulación (sin CanSat conectado)
# -------------------------------------------------------------------------------
def iniciar_simulacion():
    global modo_simulacion, sim_t
    if ser is not None:
        desconectar()
    modo_simulacion = True
    sim_t = 0.0
    btn_simulacion.config(text="Detener Simulación", command=detener_simulacion)
    simular_datos()


def detener_simulacion():
    global modo_simulacion
    modo_simulacion = False
    btn_simulacion.config(text="Iniciar Simulación", command=iniciar_simulacion)


def simular_datos():
    global sim_t
    if not modo_simulacion:
        return
    sim_t += 1
    altitud = max(0.0, 500 - 2.5 * sim_t)
    presion = 1013.25 * (1 - altitud / 44330) ** 5.255
    datos = (
        [random.uniform(-40, 40) for _ in range(3)]          # mag (uT)
        + [random.uniform(-180, 180) for _ in range(3)]      # gyro (dps)
        + [random.uniform(-10, 10) for _ in range(3)]        # acc (m/s2)
        + [presion, random.uniform(20, 30), altitud, LAT_FIJA, LON_FIJA, max(0, 100 - sim_t * 0.05)]
    )
    cola_datos.put(datos)
    root.after(500, simular_datos)


# -------------------------------------------------------------------------------
# Procesamiento en el hilo principal
# -------------------------------------------------------------------------------
def procesar_datos():
    ultimo = None
    while not cola_datos.empty():
        d = cola_datos.get()
        ultimo = d
        agregar(mag_hist, d[0:3])
        agregar(gyro_hist, d[3:6])
        agregar(acc_hist, d[6:9])
    if ultimo is not None:
        presion, temp, alt, _lat, _lon, bat = ultimo[9:15]  # lat/lon se ignoran: mapa fijo
        label_temp.config(text=f"{temp:.1f} °C")
        label_pres.config(text=f"{presion:.1f} hPa")
        label_alt.config(text=f"{alt:.1f} m")
        label_bat.config(text=f"{bat:.0f} %")
        dibujar(fig_mag, ax_mag, label_g_mag, mag_hist, "Mag")
        dibujar(fig_gyro, ax_gyro, label_g_gyro, gyro_hist, "Gyro")
        dibujar(fig_acc, ax_acc, label_g_acc, acc_hist, "Acc")
    root.after(100, procesar_datos)


def agregar(hist, xyz):
    for serie, v in zip(hist, xyz):
        serie.append(v)
        if len(serie) > HIST:
            serie.pop(0)


def dibujar(fig, ax, label, hist, nombre):
    ax.clear()
    for serie, eje, color in zip(hist, "XYZ", ("blue", "green", "red")):
        ax.fill_between(range(len(serie)), serie, alpha=0.3, label=f"{eje} {nombre}", color=color)
    ax.legend(loc="upper left", fontsize=7)
    ax.autoscale()
    canvas = FigureCanvasAgg(fig)
    buf = io.BytesIO()
    canvas.print_png(buf)
    buf.seek(0)
    img = Image.open(buf).resize((label.winfo_width() or 300, label.winfo_height() or 200), Image.LANCZOS)
    foto = ImageTk.PhotoImage(img)
    label.config(image=foto)
    label.image = foto


class MapaSeguro(TkinterMapView):
    """TkinterMapView que crea las imágenes Tk sólo en el hilo principal.

    La librería crea ImageTk.PhotoImage desde hilos secundarios; con Tcl/Tk 9
    (Python recientes) eso falla y el mapa queda en blanco. Aquí el hilo sólo
    descarga el PNG y la conversión se hace en el hilo de la interfaz.
    También se desactiva la precarga masiva de mosaicos (política de OSM).
    """

    def pre_cache(self):
        return

    def request_image(self, zoom, x, y, db_cursor=None):
        try:
            img = Image.open(self.request_image_from_server(self.tile_server, zoom, x, y))
            img.load()
            return img
        except Exception as e:
            print(f"No se pudo descargar mosaico {zoom}/{x}/{y}: {e}")
            return self.empty_tile_image

    def update_canvas_tile_images(self):
        while self.image_load_queue_results and self.running:
            (zoom, x, y), canvas_tile, image = self.image_load_queue_results.pop(0)
            if isinstance(image, Image.Image):
                image = ImageTk.PhotoImage(image)
                self.tile_image_cache[f"{zoom}{x}{y}"] = image
            if zoom == round(self.zoom):
                canvas_tile.set_image(image)
        if self.running:
            self.after(10, self.update_canvas_tile_images)


def cerrar(event=None):
    desconectar()
    root.destroy()


# -------------------------------------------------------------------------------
# Ventana principal
# -------------------------------------------------------------------------------
root = tk.Tk()
root.title("J-CANSAT Ground Station")
screen_width = root.winfo_screenwidth()
screen_height = root.winfo_screenheight()
root.geometry(f"{screen_width}x{screen_height}+0+0")
root.attributes("-fullscreen", True)
root.update_idletasks()

# Fondo
fondo = Image.open(os.path.join(BASE_DIR, "by.png")).resize((screen_width, screen_height), Image.LANCZOS)
fondo_foto = ImageTk.PhotoImage(fondo)
fondo_label = tk.Label(root, image=fondo_foto, bd=0)
fondo_label.place(x=0, y=0, relwidth=1, relheight=1)
fondo_label.image = fondo_foto

style = ttk.Style()
style.configure("TCombobox", padding=5)
style.configure("TButton", padding=5)

# --- Conexión (arriba a la derecha, sobre el satélite) ---
x, y, w, h = esc(2520, 50, 260, 70)
tk.Label(root, text="CONEXIÓN", bg="#0078d7", fg="white",
         font=("Helvetica", fuente(28), "bold")).place(x=x, y=y, width=w, height=h)

x, y, w, h = esc(2800, 50, 480, 70)
combobox_puertos = ttk.Combobox(root, style="TCombobox", state="readonly")
combobox_puertos.place(x=x, y=y, width=w, height=h)

x, y, w, h = esc(3300, 50, 300, 70)
ttk.Button(root, text="Actualizar", command=actualizar_puertos).place(x=x, y=y, width=w, height=h)

x, y, w, h = esc(3300, 140, 300, 70)
btn_conectar = ttk.Button(root, text="Conectar", command=conectar)
btn_conectar.place(x=x, y=y, width=w, height=h)

x, y, w, h = esc(2800, 140, 480, 70)
btn_simulacion = ttk.Button(root, text="Iniciar Simulación", command=iniciar_simulacion)
btn_simulacion.place(x=x, y=y, width=w, height=h)

x, y, w, h = esc(3300, 230, 300, 70)
ttk.Button(root, text="Salir (Esc)", command=cerrar).place(x=x, y=y, width=w, height=h)

# --- Datos (panel izquierdo; orden de los íconos del fondo) ---
def crear_dato(y4k):
    x, y, w, h = esc(245, y4k, 300, 70)
    lbl = tk.Label(root, text="--", font=("Helvetica", fuente(36), "bold"), bg="#ffffff")
    lbl.place(x=x, y=y, width=w, height=h)
    return lbl

label_temp = crear_dato(745)   # termómetro
label_pres = crear_dato(1065)  # presión
label_alt = crear_dato(1385)   # altitud
label_bat = crear_dato(1700)   # batería

# --- Mapa (recuadro grande central) ---
x, y, w, h = esc(734, 600, 1574, 1416)
map_widget = MapaSeguro(root, width=w, height=h, corner_radius=0, user_agent=APP_NAME)
map_widget.place(x=x, y=y)
map_widget.set_position(LAT_FIJA, LON_FIJA)
map_widget.set_zoom(ZOOM_FIJO)
map_widget.set_marker(LAT_FIJA, LON_FIJA, text="CanSat · Valle de Bravo")

x, y, w, h = esc(734, 2030, 1574, 60)
tk.Label(root, text=f"Valle de Bravo   ·   Lat {LAT_FIJA:.5f}   Lon {LON_FIJA:.5f}",
         font=("Helvetica", fuente(30), "bold"), bg="#0b1a2e", fg="white", anchor="w"
         ).place(x=x, y=y, width=w, height=h)

# --- Gráficas (recuadros de la derecha) ---
def crear_grafica(x4k, y4k, titulo):
    fig = mpl_fig.Figure(figsize=(4, 3), dpi=100)
    ax = fig.add_axes([0.1, 0.1, 0.85, 0.85])
    x, y, w, h = esc(x4k, y4k, 600, 400)
    lbl = tk.Label(root, bg="white", bd=0)
    lbl.place(x=x, y=y, width=w, height=h)
    tk.Label(root, text=titulo, font=("Helvetica", fuente(28), "bold"), bg="#0078d7", fg="white"
             ).place(x=x, y=y - fuente(28) * 2, width=w, height=fuente(28) * 2)
    return fig, ax, lbl

fig_mag, ax_mag, label_g_mag = crear_grafica(2460, 1120, "Magnetometer")
fig_acc, ax_acc, label_g_acc = crear_grafica(3200, 1120, "Accelerometer")
fig_gyro, ax_gyro, label_g_gyro = crear_grafica(2810, 1550, "Gyroscope")

actualizar_puertos()
root.bind("<Escape>", cerrar)
root.protocol("WM_DELETE_WINDOW", cerrar)
root.after(100, procesar_datos)
root.mainloop()
