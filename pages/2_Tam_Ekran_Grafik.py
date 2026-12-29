import re
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Tam Ekran Grafik", page_icon="📊", layout="wide")

st.markdown("""
<style>
.block-container {max-width:100%; padding: .6rem 1rem .5rem 1rem;}
[data-testid="stPlotlyChart"] {width:100%;}
section[data-testid="stSidebar"] {min-width:310px; max-width:370px;}
</style>
""", unsafe_allow_html=True)

st.title("📊 Tam Ekran Grafik İnceleme")

with st.sidebar:
    st.header("Excel dosyası")
    uploaded = st.file_uploader("Excel dosyasını yükle", type=["xlsx", "xls"])

if uploaded is None:
    st.info("Başlamak için sol panelden Excel dosyanızı yükleyin.")
    st.stop()

try:
    book = pd.ExcelFile(uploaded)
    with st.sidebar:
        sheet = st.selectbox("Çalışma sayfası", book.sheet_names)
    df = pd.read_excel(book, sheet_name=sheet)
except Exception as e:
    st.error(f"Excel okunamadı: {e}")
    st.stop()

if df.empty:
    st.error("Seçilen sayfada veri yok.")
    st.stop()

df.columns = [str(c) for c in df.columns]
cols = list(df.columns)

with st.sidebar:
    st.header("Grafik ayarları")
    time_col = st.selectbox("X ekseni – süre", cols)
    ycols = [c for c in cols if c != time_col]
    selected = st.multiselect("Y sütunları", ycols, default=ycols[:min(3, len(ycols))])
    title = st.text_input("Grafik başlığı", "Zamana bağlı ölçümler")
    x_title = st.text_input("X ekseni adı", time_col)
    height = st.slider("Grafik yüksekliği (px)", 650, 1600, 1050, 50)
    line_width = st.slider("Çizgi kalınlığı", 1, 5, 2)
    markers = st.checkbox("Veri noktalarını göster", False)
    rangeslider = st.checkbox("Alt zaman kaydırıcısı", False)
    scroll_zoom = st.checkbox("Fare tekerleğiyle zoom", True)

if not selected:
    st.warning("En az bir Y sütunu seçin.")
    st.stop()

settings = {}
with st.sidebar:
    st.divider()
    st.header("Seri / Y ekseni ayarları")
    st.caption("Aynı eksen numarası aynı ölçeği paylaşır. Başlangıçta tüm seriler 1. eksendedir.")
    for i, col in enumerate(selected):
        with st.expander(col, expanded=(i < 2)):
            axis_no = st.selectbox("Y ekseni numarası", [1, 2, 3, 4], index=0, key=f"axis_{i}_{col}")
            axis_name = st.text_input("Eksen başlığı", col, key=f"axisname_{i}_{col}")
            scale = st.selectbox("Ölçek", ["Doğrusal", "Logaritmik"], key=f"scale_{i}_{col}")
            manual = st.checkbox("Aralığı elle ayarla", key=f"manual_{i}_{col}")
            yrange = None
            if manual:
                a, b = st.columns(2)
                low = a.number_input("Minimum", value=0.0, key=f"low_{i}_{col}")
                high = b.number_input("Maksimum", value=100.0, key=f"high_{i}_{col}")
                if high > low:
                    yrange = [float(low), float(high)]
                else:
                    st.error("Maksimum minimumdan büyük olmalı.")
            settings[col] = {"axis": axis_no, "name": axis_name or col, "scale": scale, "range": yrange}

# X sütununu süre (ISO 8601 dahil), tarih veya sayı olarak tanı.
raw = df[time_col]
x = raw.copy()
kind = "category"
iso = re.compile(r"^P(?:(?P<d>\d+(?:\.\d+)?)D)?(?:T(?:(?P<h>\d+(?:\.\d+)?)H)?(?:(?P<m>\d+(?:\.\d+)?)M)?(?:(?P<s>\d+(?:\.\d+)?)S)?)?$", re.I)

def iso_seconds(v):
    if pd.isna(v): return float("nan")
    m = iso.match(str(v).strip())
    if not m: return float("nan")
    g = m.groupdict()
    return float(g["d"] or 0)*86400 + float(g["h"] or 0)*3600 + float(g["m"] or 0)*60 + float(g["s"] or 0)

if pd.api.types.is_datetime64_any_dtype(raw):
    kind = "datetime"
elif pd.api.types.is_timedelta64_dtype(raw):
    x, kind = raw.dt.total_seconds(), "duration"
elif pd.api.types.is_numeric_dtype(raw):
    x, kind = pd.to_numeric(raw, errors="coerce"), "numeric"
else:
    txt = raw.astype("string").str.strip()
    count = raw.notna().sum()
    sec = txt.map(iso_seconds)
    if count and sec.notna().sum()/count >= .8:
        x, kind = sec.astype(float), "duration"
    else:
        td = pd.to_timedelta(txt, errors="coerce")
        if count and td.notna().sum()/count >= .8:
            x, kind = td.dt.total_seconds(), "duration"
        else:
            dates = pd.to_datetime(txt, errors="coerce")
            if count and dates.notna().sum()/count >= .8:
                x, kind = dates, "datetime"
            else:
                nums = pd.to_numeric(txt, errors="coerce")
                if count and nums.notna().sum()/count >= .8:
                    x, kind = nums, "numeric"

if kind == "duration":
    x_title = f"{x_title} (saniye)"

fig = go.Figure()
axis_info = {}
for col, s in settings.items():
    n = s["axis"]
    axis_info.setdefault(n, s)
    y = pd.to_numeric(df[col], errors="coerce")
    valid = x.notna() & y.notna()
    if not valid.any():
        st.warning(f"{col}: sayısal veri bulunamadı.")
        continue
    xv = x.loc[valid]
    if kind == "datetime":
        xp = pd.to_datetime(xv).dt.to_pydatetime().tolist()
    elif kind in ("duration", "numeric"):
        xp = pd.to_numeric(xv).astype(float).tolist()
    else:
        xp = xv.astype(str).tolist()
    fig.add_trace(go.Scattergl(
        x=xp, y=y.loc[valid].astype(float).tolist(),
        name=col, yaxis="y" if n == 1 else f"y{n}",
        mode="lines+markers" if markers else "lines",
        line={"width": line_width}, marker={"size": 4},
        hovertemplate=f"<b>{col}</b><br>%{{x}}<br>%{{y}}<extra></extra>"
    ))

axes = {}
for n, s in axis_info.items():
    side = "left" if n in (1, 3) else "right"
    conf = {
        "title": {"text": s["name"], "standoff": 12},
        "side": side, "anchor": "free",
        "position": 0 if side == "left" else 1,
        "overlaying": "y" if n != 1 else None,
        "showgrid": n == 1, "zeroline": False, "automargin": True,
        "type": "log" if s["scale"] == "Logaritmik" else "linear",
    }
    if n != 1: conf["autoshift"] = True
    if s["range"] is not None: conf["range"] = s["range"]
    axes["yaxis" if n == 1 else f"yaxis{n}"] = conf

fig.update_layout(
    title={"text": title, "x": .01},
    height=height, autosize=True,
    margin={"l": 95, "r": 95, "t": 80, "b": 55},
    paper_bgcolor="white", plot_bgcolor="white",
    hovermode="x", dragmode="zoom",
    legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
    xaxis={
        "title": x_title,
        "type": "date" if kind == "datetime" else ("linear" if kind in ("numeric", "duration") else "category"),
        "showgrid": True, "automargin": True,
        "rangeslider": {"visible": rangeslider},
    },
    **axes,
)

st.caption("Yakınlaştırmak için grafikte alan seçin. Pan ile sürükleyin; Autoscale ile görünümü sıfırlayın.")
st.plotly_chart(fig, use_container_width=True, config={
    "scrollZoom": scroll_zoom, "displaylogo": False, "responsive": True,
    "displayModeBar": True, "modeBarButtonsToAdd": ["drawrect", "eraseshape"]
})

with st.expander("Seçili verileri görüntüle"):
    st.dataframe(df[[time_col] + selected], use_container_width=True, height=300)

st.download_button(
    "Seçili verileri CSV olarak indir",
    data=df[[time_col] + selected].to_csv(index=False).encode("utf-8-sig"),
    file_name="grafik_verileri.csv", mime="text/csv"
)
