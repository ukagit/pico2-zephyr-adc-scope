# Pico 2 W ADC-DMA Scope mit Zephyr

## Benutzerhandbuch

Dieses Projekt verwendet einen Raspberry Pi Pico 2 W als einfaches USB-Oszilloskop und Spektrumanalysator. Der RP2350 tastet ein analoges Signal über ADC0 ab, überträgt die Messwerte per DMA in einen Ringpuffer und sendet sie binär über USB an einen Linux-PC. Python stellt Signalform und FFT dar.

## Funktionen

- Raspberry Pi Pico 2 W mit Zephyr RTOS
- ADC0 auf GP26
- 12-Bit-ADC, Speicherung als `uint16`
- Abtastrate: 400.000 Samples/s
- DMA-Blöcke mit 1024 Samples
- Ringpuffer mit 8 DMA-Blöcken
- Zephyr-Shell über USB CDC ACM
- Binäre Messdatenübertragung
- Einzelaufnahme als RAW-Datei
- Scope- und FFT-Darstellung unter Linux
- Live-Monitoring mit 5 bis 10 Aktualisierungen pro Sekunde

## Systemaufbau

```text
Analogsignal
    │
    ▼
GP26 / ADC0
    │ 400 kSamples/s
    ▼
ADC-FIFO
    │ DREQ
    ▼
DMA → Ringpuffer → USB CDC ACM → Python → Scope und FFT
```

## Elektrischer Anschluss

| Pico 2 W | Funktion |
|---|---|
| GP26 | ADC0, Signaleingang |
| GND | Signalmasse |

Zulässiger Spannungsbereich am GP26:

```text
0,0 V bis 3,3 V
```

Negative Spannungen und Spannungen oberhalb von 3,3 V können den Pico beschädigen.

Für ein symmetrisches Wechselspannungssignal wird ein Gleichspannungsoffset benötigt. Ein geeigneter Test mit einem Funktionsgenerator ist:

```text
Signalform : Sinus
Frequenz   : 10 kHz
Offset     : etwa 1,65 V
Amplitude  : etwa 1 Vss
```

Vor dem Anschluss die Ausgangsspannung mit einem richtigen Oszilloskop oder Multimeter kontrollieren.

## Frequenzbereich

Bei 400 kSamples/s beträgt die theoretische Nyquist-Grenze:

```text
200 kHz
```

Ein Signal nahe 200 kHz besitzt jedoch nur zwei Samples pro Periode. Frequenzanteile können dort noch erkannt werden, aber Signalform und Amplitude werden nicht mehr zuverlässig dargestellt.

Empfohlene praktische Bereiche:

| Anwendung | Empfohlener Bereich |
|---|---:|
| Gute Scope-Darstellung | 0 bis etwa 100 kHz |
| Eingeschränkt nutzbar | 100 bis etwa 150 kHz |
| Nur Grenzbereich/Nachweis | 150 bis 200 kHz |

Vor dem späteren Anschluss eines HF-Mischers ist ein Anti-Aliasing-Tiefpass erforderlich.

## Projektverzeichnis

```text
/home/ulrich/Dokumente/zephyrproject/apps/adc_stream
├── CMakeLists.txt
├── app.overlay
├── prj.conf
├── src
│   ├── adc_dma.c
│   ├── adc_dma.h
│   ├── main.c
│   └── stream_protocol.h
└── tools
    ├── adc_reader.py
    ├── scope.py
    └── live_scope.py
```

## Entwicklungsumgebung aktivieren

```bash
cd /home/ulrich/Dokumente/zephyrproject
source .venv/bin/activate
```

Benötigte Python-Pakete:

```bash
pip install pyserial numpy matplotlib
```

## Firmware bauen

```bash
cd /home/ulrich/Dokumente/zephyrproject

west build -p always \
  -S cdc-acm-console \
  -b rpi_pico2/rp2350a/m33/w \
  apps/adc_stream
```

Ein erfolgreicher Build endet ungefähr mit:

```text
Linking C executable zephyr/zephyr.elf
Converted to uf2
Wrote ... bytes to zephyr.uf2
```

Die Firmware befindet sich danach hier:

```text
/home/ulrich/Dokumente/zephyrproject/build/zephyr/zephyr.uf2
```

## Firmware flashen

BOOTSEL gedrückt halten, Pico per USB verbinden und anschließend ausführen:

```bash
cd /home/ulrich/Dokumente/zephyrproject
west flash -d build --runner uf2
```

Beispiel:

```text
Copying UF2 file to '/media/ulrich/RP2350'
```

Nach dem Kopieren startet der Pico automatisch neu.

## USB-Port feststellen

```bash
ls -l /dev/ttyACM*
ls -l /dev/serial/by-id/
```

Typischer Gerätename:

```text
/dev/ttyACM0
```

Der Benutzer muss Mitglied der Gruppe `dialout` sein. Prüfen mit:

```bash
groups
```

## Zephyr-Shell verwenden

```bash
picocom /dev/ttyACM0 -b 115200
```

Shell-Hilfe:

```text
pico> adc
adc - ADC DMA commands
Subcommands:
  status
  start
  stop
```

Status anzeigen:

```text
pico> adc status
```

Beispiel:

```text
running: no
rate: 400000 samples/s
block: 1024 samples
produced: 0
sent: 0
dropped: 0
DMA errors: 0
remaining: 0
```

Aufnahme stoppen:

```text
pico> adc stop
```

Picocom beenden:

```text
Ctrl+A, danach Ctrl+X
```

Während ein Python-Programm auf den Pico zugreift, darf Picocom nicht gleichzeitig geöffnet sein.

## Einzelaufnahme erzeugen

Ein DMA-Block:

```bash
cd /home/ulrich/Dokumente/zephyrproject

python apps/adc_stream/tools/adc_reader.py \
  --port /dev/ttyACM0 \
  --blocks 1 \
  --output capture.raw
```

Erwartete Ausgabe:

```text
Block 1/1  Sequence=0  Rate=400000  Samples=1024  Dropped=0
Samples     : 1024
Samplerate  : 400000 Samples/s
Dauer       : 0.002560 s
Dateigröße  : 2048 Bytes
```

Dateigröße kontrollieren:

```bash
stat -c '%s Bytes' capture.raw
```

Ein Block muss genau 2048 Bytes enthalten:

```text
1024 Samples × 2 Bytes = 2048 Bytes
```

Vier Blöcke aufnehmen:

```bash
python apps/adc_stream/tools/adc_reader.py \
  --port /dev/ttyACM0 \
  --blocks 4 \
  --output capture.raw
```

## RAW-Datei auswerten

```bash
python - <<'PY'
import numpy as np

samples = np.fromfile("capture.raw", dtype="<u2")
samples &= 0x0fff

voltage = samples.astype(float) * 3.3 / 4095

print("Samples :", len(samples))
print("ADC min :", samples.min())
print("ADC max :", samples.max())
print("ADC avg :", samples.mean())
print("ADC std :", samples.std())
print("Volt min:", voltage.min())
print("Volt max:", voltage.max())
print("Volt avg:", voltage.mean())
PY
```

## Einzelbild-Scope starten

```bash
python apps/adc_stream/tools/scope.py \
  --port /dev/ttyACM0
```

Das Programm zeigt:

- Zeitverlauf
- FFT
- dominante Frequenz
- Minimum und Maximum
- Gleichspannungsanteil
- Spitze-Spitze-Spannung
- AC-Effektivwert

Grafik speichern:

```bash
python apps/adc_stream/tools/scope.py \
  --port /dev/ttyACM0 \
  --save scope_10khz.png
```

## Live-Scope starten

Standardbetrieb mit fünf Aktualisierungen pro Sekunde:

```bash
python apps/adc_stream/tools/live_scope.py \
  --port /dev/ttyACM0 \
  --fps 5
```

Für ein 10-kHz-Signal:

```bash
python apps/adc_stream/tools/live_scope.py \
  --port /dev/ttyACM0 \
  --fps 5 \
  --time-us 500 \
  --freq-max 30000
```

Für einen größeren Frequenzbereich:

```bash
python apps/adc_stream/tools/live_scope.py \
  --port /dev/ttyACM0 \
  --fps 5 \
  --time-us 500 \
  --freq-max 200000
```

Das Fenster schließen oder `Ctrl+C` drücken, um das Programm zu beenden.

## Parameter des Live-Scopes

| Parameter | Bedeutung | Beispiel |
|---|---|---|
| `--port` | USB-CDC-Gerät | `/dev/ttyACM0` |
| `--fps` | Aktualisierungen pro Sekunde | `5` |
| `--time-us` | sichtbarer Scope-Zeitraum | `500` |
| `--freq-max` | obere FFT-Anzeigegrenze in Hz | `30000` |

`--time-us` beeinflusst nur die Zeitdarstellung. `--freq-max` begrenzt den sichtbaren FFT-Bereich.

Bei mehrzeiligen Shell-Befehlen muss der Backslash das letzte Zeichen der Zeile sein. Hinter `\` dürfen keine Leerzeichen stehen.

## Trigger

Das Live-Scope verwendet einen Software-Trigger auf eine steigende Flanke. Ohne Trigger würde jeder DMA-Block an einer anderen Signalphase beginnen und die Kurve beim Aktualisieren horizontal springen.

Der Trigger beeinflusst nur die Scope-Darstellung. Die FFT wird aus dem vollständigen DMA-Block berechnet.

## Binärprotokoll

Jeder Messblock beginnt mit einem 20 Byte langen Header:

| Feld | Datentyp | Bedeutung |
|---|---|---|
| `magic` | `uint32` | Kennung `ADC1` |
| `sequence` | `uint32` | fortlaufende Blocknummer |
| `sample_rate` | `uint32` | Abtastrate |
| `sample_count` | `uint16` | Samples im Block |
| `flags` | `uint16` | reserviert |
| `dropped_blocks` | `uint32` | verlorene Blöcke |

Danach folgen 1024 Little-Endian-`uint16`-Samples. Nutzdaten sind jeweils die unteren 12 Bit.

## Typische Fehler

### Port kann nicht geöffnet werden

```text
could not open port /dev/ttyACM0
```

Prüfen:

```bash
ls -l /dev/ttyACM*
```

Picocom oder ein anderes Programm darf den Port nicht gleichzeitig geöffnet halten.

### `adc: command not found`

Es läuft eine alte oder falsche Firmware. App erneut bauen und `zephyr.uf2` flashen.

### `running: yes`, aber `produced: 0`

DMA-DREQ prüfen. Für RP2350 muss die Konfiguration verwenden:

```c
.dma_slot = RPI_PICO_DMA_DREQ_TO_SLOT(DREQ_ADC),
```

### DMA-Gerät fehlt beim Build

`app.overlay` muss DMA aktivieren:

```dts
&dma {
	status = "okay";
};
```

### USB-Timeout nach einem Teil des Blocks

Der neue Zephyr-USB-Stack benötigt einen ausreichend großen CDC-Puffer:

```ini
CONFIG_USBD_CDC_ACM_BUF_POOL=y
CONFIG_USBD_CDC_ACM_BUF_POOL_SIZE=4096
```

Die USB-Ausgabe wird zusätzlich nach jeweils 64 Bytes kurz pausiert, damit der CDC-Puffer abfließen kann.

### FFT zeigt nichts

`--freq-max` muss größer als die angelegte Signalfrequenz sein. Bei einem Signal von 100 kHz ist `--freq-max 50000` zu klein.

### Scope-Kurve springt

Software-Trigger aktivieren beziehungsweise `live_scope.py` mit Triggerfunktion verwenden.

## Aktuelle technische Begrenzung

Das Live-Scope erzeugt derzeit wiederholte Einzelaufnahmen. Es ist noch kein lückenloser Rohdatenstrom mit 400 kSamples/s.

Shell und Binärdaten verwenden denselben CDC-ACM-Port. Durch die absichtlich gepufferte und gedrosselte Übertragung sind etwa 5 bis 10 Scope-Aktualisierungen pro Sekunde sinnvoll.

Für den nächsten Ausbau ist vorgesehen:

1. separater USB-Bulk-Endpunkt für Messdaten
2. Shell weiterhin über CDC ACM
3. kontinuierlicher DMA-Ping-Pong-Betrieb
4. CMSIS-DSP für Filter, I/Q und FFT
5. digitale Mischung einer 100-kHz-ZF
6. Decimation und CW-Filter

## Kurzreferenz

Firmware bauen:

```bash
west build -p always -S cdc-acm-console \
  -b rpi_pico2/rp2350a/m33/w apps/adc_stream
```

Flashen:

```bash
west flash -d build --runner uf2
```

Shell:

```bash
picocom /dev/ttyACM0 -b 115200
```

Einzelaufnahme:

```bash
python apps/adc_stream/tools/adc_reader.py \
  --port /dev/ttyACM0 --blocks 1 --output capture.raw
```

Live-Scope:

```bash
python apps/adc_stream/tools/live_scope.py \
  --port /dev/ttyACM0 --fps 5
```

