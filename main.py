import math
import os
import struct
import zlib
import threading
import webbrowser
import requests

from kivy.app import App
from kivy.clock import Clock
from kivy.animation import Animation
from kivy.metrics import dp
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy_garden.mapview import MapView, MapMarker, MapSource

BG = (0.04, 0.03, 0.11, 1)
PANEL = (0.12, 0.08, 0.24, 1)
PURPLE = (0.43, 0.20, 0.85, 1)
CYAN = (0, 0.8, 1, 1)
RED = (0.95, 0.12, 0.22, 1)
WHITE = (1, 1, 1, 1)
STREET = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
SAT = ('https://server.arcgisonline.com/ArcGIS/rest/services/'
       'World_Imagery/MapServer/tile/{z}/{y}/{x}')
HEADERS = {'User-Agent': 'MedMap/4.1 (personal hospital locator)'}
Window.clearcolor = BG


def icon_file(path, hospital):
    n = 48
    raw = bytearray()
    for y in range(n):
        raw.append(0)
        for x in range(n):
            dx, dy = x - 23.5, y - 23.5
            d = math.hypot(dx, dy)
            if d > 23:
                pixel = (0, 0, 0, 0)
            elif d > 20:
                pixel = (255, 255, 255, 255)
            elif hospital and ((abs(dx) < 5 and abs(dy) < 15) or
                               (abs(dy) < 5 and abs(dx) < 15)):
                pixel = (255, 255, 255, 255)
            elif hospital:
                pixel = (235, 35, 55, 255)
            else:
                pixel = (20, 145, 255, 255)
            raw.extend(pixel)
    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data +
                struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))
    header = struct.pack('>2I5B', n, n, 8, 6, 0, 0, 0)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header))
        f.write(chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))
    return path


class Pill(Button):
    def __init__(self, bg=PURPLE, **kw):
        super().__init__(**kw)
        self.background_normal = ''
        self.background_down = ''
        self.background_color = (0, 0, 0, 0)
        self.color = WHITE
        with self.canvas.before:
            Color(*bg)
            self.shape = RoundedRectangle(pos=self.pos, size=self.size)
        self.bind(pos=self.update_shape, size=self.update_shape)
        self.update_shape()

    def update_shape(self, *args):
        self.shape.pos = self.pos
        self.shape.size = self.size
        self.shape.radius = [min(self.width, self.height) / 2]


class MedMap(App):
    def build(self):
        self.title = 'MedMap'
        self.root_ui = FloatLayout()
        self.markers = []
        self.user_marker = None
        self.location = None
        self.gps = None
        self.mode = 'Street'
        self.filt = 'All'
        self.search_id = 0
        self.request_id = 0
        self.hicon = icon_file(os.path.join(self.user_data_dir, 'hospital.png'), True)
        self.uicon = icon_file(os.path.join(self.user_data_dir, 'location.png'), False)
        self.intro()
        return self.root_ui

    def intro(self):
        intro = FloatLayout()
        for text, size, y, delay in [
            ('MEDMAP', '46sp', .72, 0),
            ('Medical Facility Locator', '19sp', .59, .3),
            ('+', '70sp', .46, .5),
            ('MADE BY DILRAJ', '32sp', .28, .9),
            ('Street / Satellite / GPS', '15sp', .17, 1.3)]:
            lbl = Label(text=text, font_size=size, color=CYAN,
                        size_hint=(1, .15), pos_hint={'center_x': .5,
                        'center_y': y}, opacity=0)
            intro.add_widget(lbl)
            def fade(dt, w=lbl):
                Animation(opacity=1, duration=.65).start(w)
            Clock.schedule_once(fade, delay)
        self.root_ui.add_widget(intro)
        Clock.schedule_once(self.start_map, 3.5)

    def source(self, mode):
        return MapSource(url=SAT if mode == 'Satellite' else STREET,
                         cache_key='medmap_sat' if mode == 'Satellite' else 'medmap_street',
                         min_zoom=0, max_zoom=19)

    def start_map(self, dt):
        self.root_ui.clear_widgets()
        self.map = MapView(lat=30.0, lon=75.8, zoom=10,
                           map_source=self.source('Street'))
        self.root_ui.add_widget(self.map)
        top = BoxLayout(size_hint=(.96, None), height=dp(48), spacing=dp(5),
                        pos_hint={'center_x': .5, 'top': .98})
        menu = Pill(text='Menu', size_hint_x=.23)
        menu.bind(on_release=self.menu)
        self.search = TextInput(hint_text='City or village', multiline=False,
                                background_normal='', background_active='',
                                background_color=PANEL, foreground_color=WHITE,
                                cursor_color=CYAN, font_size='16sp')
        self.search.bind(on_text_validate=self.search_place)
        go = Pill(text='Go', bg=CYAN, size_hint_x=.18)
        go.bind(on_release=self.search_place)
        for w in (menu, self.search, go):
            top.add_widget(w)
        self.root_ui.add_widget(top)
        controls = BoxLayout(orientation='vertical', size_hint=(None, None),
                             size=(dp(48), dp(156)), spacing=dp(6),
                             pos_hint={'right': .97, 'center_y': .5})
        for text, func in [('+', self.zoom_in), ('-', self.zoom_out),
                           ('GPS', self.start_gps)]:
            b = Pill(text=text)
            b.bind(on_release=func)
            controls.add_widget(b)
        self.root_ui.add_widget(controls)
        bottom = BoxLayout(size_hint=(.94, None), height=dp(48), spacing=dp(8),
                           pos_hint={'center_x': .5, 'y': .035})
        for text, func in [('Find Hospitals', self.find_hospitals),
                           ('Map Layers', self.layers)]:
            b = Pill(text=text)
            b.bind(on_release=func)
            bottom.add_widget(b)
        self.root_ui.add_widget(bottom)
        self.status = Label(text='OpenStreetMap contributors | Esri imagery',
                            font_size='11sp', size_hint=(.96, None), height=dp(28),
                            pos_hint={'center_x': .5, 'y': .12})
        self.root_ui.add_widget(self.status)

    def zoom_in(self, *args):
        self.map.zoom = min(19, self.map.zoom + 1)

    def zoom_out(self, *args):
        self.map.zoom = max(2, self.map.zoom - 1)

    def popup(self, title, content):
        p = Popup(title=title, content=content, size_hint=(.9, .75))
        p.open()
        return p

    def choices(self, title, items):
        box = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(8))
        p = Popup(title=title, content=box, size_hint=(.88, .8))
        for text, func in items:
            b = Pill(text=text)
            def run(instance, f=func):
                p.dismiss()
                Clock.schedule_once(lambda dt: f(), .1)
            b.bind(on_release=run)
            box.add_widget(b)
        close = Pill(text='Close', bg=RED)
        close.bind(on_release=p.dismiss)
        box.add_widget(close)
        p.open()

    def menu(self, *args):
        self.choices('MedMap settings', [
            ('Map layers', self.layers), ('My location', self.start_gps),
            ('Facility filters', self.filters), ('Clear markers', self.clear),
            ('Reset map', self.reset), ('About', self.about)])

    def layers(self, *args):
        self.choices('Map layers', [
            ('Street', lambda: self.layer('Street')),
            ('Satellite', lambda: self.layer('Satellite'))])

    def layer(self, mode):
        lat, lon, zoom = self.map.lat, self.map.lon, self.map.zoom
        self.mode = mode
        self.map.map_source = self.source(mode)
        self.map.center_on(lat, lon)
        self.map.zoom = zoom
        self.status.text = mode + ' view'

    def filters(self, *args):
        def select(value):
            self.filt = value
            self.find_hospitals()
        self.choices('Facility filters', [(v, lambda x=v: select(x))
                     for v in ('All', 'Hospital', 'Clinic')])

    def clear(self, *args):
        self.request_id += 1
        for m in self.markers:
            self.map.remove_marker(m)
        self.markers = []
        self.status.text = 'Markers cleared'

    def reset(self, *args):
        self.search_id += 1
        self.clear()
        self.filt = 'All'
        self.search.text = ''
        self.layer('Street')
        self.map.center_on(30.0, 75.8)
        self.map.zoom = 10

    def about(self, *args):
        self.message('About MedMap', 'MEDMAP\nMedical Facility Locator\n\n'
                     'Street and satellite maps\nHospital and clinic search\n'
                     'GPS and straight-line distance\n\nMADE BY DILRAJ')

    def message(self, title, text):
        self.popup(title, Label(text=text, font_size='17sp',
                                halign='center', color=WHITE))

    def search_place(self, *args):
        q = self.search.text.strip()
        if not q:
            return
        self.search.focus = False
        self.search_id += 1
        rid = self.search_id
        self.status.text = 'Searching...'
        def worker():
            try:
                r = requests.get('https://nominatim.openstreetmap.org/search',
                                 params={'q': q, 'format': 'json', 'limit': 1},
                                 headers=HEADERS, timeout=25)
                r.raise_for_status()
                data = r.json()
                if not data:
                    raise ValueError('Not found')
                lat, lon = float(data[0]['lat']), float(data[0]['lon'])
                Clock.schedule_once(lambda dt: self.move(lat, lon, rid))
            except Exception:
                Clock.schedule_once(lambda dt: self.search_error(rid))
        threading.Thread(target=worker, daemon=True).start()

    def search_error(self, rid):
        if rid == self.search_id:
            self.status.text = 'Location not found or network error'

    def move(self, lat, lon, rid):
        if rid != self.search_id:
            return
        self.clear()
        self.map.center_on(lat, lon)
        self.map.zoom = 13
        self.find_hospitals()

    def start_gps(self, *args):
        if self.location:
            self.map.center_on(*self.location)
            self.map.zoom = 14
            return
        try:
            from plyer import gps
            self.gps = gps
            gps.configure(on_location=self.gps_fix, on_status=self.gps_status)
            gps.start(minTime=2000, minDistance=2)
            self.status.text = 'Waiting for GPS...'
        except Exception:
            self.message('GPS unavailable', 'Enable location and allow Pydroid\n'
                         'location permission in Android settings.\n'
                         'GPS may not be supported by Pydroid.')

    def gps_status(self, *args):
        pass

    def gps_fix(self, **kw):
        try:
            lat, lon = float(kw['lat']), float(kw['lon'])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                return
            Clock.schedule_once(lambda dt: self.update_location(lat, lon))
        except (KeyError, ValueError, TypeError):
            pass

    def update_location(self, lat, lon):
        first = self.location is None
        self.location = (lat, lon)
        if self.user_marker:
            self.map.remove_marker(self.user_marker)
        self.user_marker = MapMarker(lat=lat, lon=lon, source=self.uicon)
        self.user_marker.size = (dp(22), dp(22))
        self.map.add_marker(self.user_marker)
        if first:
            self.map.center_on(lat, lon)
            self.map.zoom = 14
            self.status.text = 'Blue dot: your location'

    def find_hospitals(self, *args):
        lat, lon = self.map.lat, self.map.lon
        self.request_id += 1
        rid = self.request_id
        types = {'All': 'hospital|clinic', 'Hospital': 'hospital',
                 'Clinic': 'clinic'}[self.filt]
        query = ('[out:json][timeout:25];'
                 'nwr["amenity"~"^(' + types + ')$"]'
                 '(around:15000,' + str(lat) + ',' + str(lon) + ');'
                 'out center 150;')
        self.status.text = 'Finding facilities...'
        def worker():
            try:
                r = requests.post('https://overpass-api.de/api/interpreter',
                                  data={'data': query}, headers=HEADERS, timeout=40)
                r.raise_for_status()
                data = r.json()
                places = []
                for item in data.get('elements', []):
                    tags = item.get('tags', {})
                    center = item.get('center', {})
                    a = item.get('lat', center.get('lat'))
                    b = item.get('lon', center.get('lon'))
                    if a is None or b is None:
                        continue
                    kind = tags.get('amenity', 'hospital')
                    places.append({'lat': a, 'lon': b, 'type': kind,
                        'name': tags.get('name', 'Unnamed ' + kind),
                        'specialty': tags.get('healthcare:speciality',
                            tags.get('healthcare:specialty', 'Not listed'))})
                Clock.schedule_once(lambda dt: self.add_places(places, rid))
            except Exception:
                Clock.schedule_once(lambda dt: self.error(rid))
        threading.Thread(target=worker, daemon=True).start()

    def error(self, rid):
        if rid == self.request_id:
            self.status.text = 'Search failed. Check internet or retry.'

    def add_places(self, places, rid):
        if rid != self.request_id:
            return
        self.clear()
        for place in places:
            m = MapMarker(lat=place['lat'], lon=place['lon'], source=self.hicon)
            m.size = (dp(24), dp(24))
            m.bind(on_release=lambda instance, p=place: self.details(p))
            self.map.add_marker(m)
            self.markers.append(m)
        self.status.text = str(len(places)) + ' facilities found'

    def distance(self, place):
        if not self.location:
            return 'Enable GPS first'
        a, b = map(math.radians, self.location)
        c, d = math.radians(place['lat']), math.radians(place['lon'])
        h = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
        km = 6371 * 2 * math.asin(math.sqrt(min(1, max(0, h))))
        return ('%.0f m' % (km*1000)) if km < 1 else ('%.2f km' % km)

    def details(self, place):
        box = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(8))
        spec = place['specialty'].replace(';', ', ').replace('_', ' ')
        info = ('Name: ' + place['name'] + '\n\nType: ' + place['type'].title() +
                '\n\nSpeciality: ' + spec + '\n\nDistance: ' + self.distance(place) +
                '\n(Straight line)')
        box.add_widget(Label(text=info, font_size='16sp', halign='center'))
        p = Popup(title='Facility details', content=box, size_hint=(.9, .75))
        def navigate(*args):
            url = ('https://www.google.com/maps/dir/?api=1&destination=' +
                   str(place['lat']) + ',' + str(place['lon']))
            webbrowser.open(url)
            p.dismiss()
        b = Pill(text='Get directions', size_hint_y=None, height=dp(48))
        b.bind(on_release=navigate)
        box.add_widget(b)
        b = Pill(text='Close', bg=RED, size_hint_y=None, height=dp(48))
        b.bind(on_release=p.dismiss)
        box.add_widget(b)
        p.open()

    def on_stop(self):
        if self.gps:
            try:
                self.gps.stop()
            except Exception:
                pass


if __name__ == '__main__':
    MedMap().run()
