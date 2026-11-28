# MotionTrack AI — starter

Selainpohjainen liikkuvien kohteiden tunnistus- ja seurantaprototyyppi.

## Ominaisuudet
- Tallennetun videon lataus ja analysointi
- Webkameran reaaliaikainen seuranta
- YOLO-objektintunnistus ja ByteTrack-seuranta
- Kohteiden ID-tunnisteet, luokat ja kuvakoordinaatit
- Liikeradan piirto ja nopeusarvio kuvapikseleinä sekunnissa (ei km/h)

## Käynnistys
Suosittelemme Python 3.10–3.12 -versiota.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```
Avaa http://127.0.0.1:8000. Ensimmäisellä käynnistyksellä Ultralytics lataa YOLO-mallin `yolo11n.pt` (internet-yhteys tarvitaan).

## Huomioita
- Webkamera toimii localhostissa tai HTTPS-yhteydellä.
- Nopeus on tässä prototyypissä px/s; km/h vaatii kameran kalibroinnin.
- Seurannan ID:t voivat vaihtua kohteen peittyessä.
- Tämä on paikallisesti ajettava prototyyppi, ei tuotantokäyttöön kovennettu palvelu.
