import io
import math
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Excel Veri Grafikleyici",
    page_icon="📈",
    layout="wide",
)

st.title("📈 Excel Veri Grafikleyici")
st.caption("Excel sütunlarını zamana karşı çiz, farklı ölçekleri bağımsız Y eksenlerinde incele.")

with st.sidebar:
    st.header("1. Excel dosyası")
    uploaded_file = st.file_uploader(
        "Excel dosyasını seç",
        type=["xlsx", "xls"],
        help="Bir Excel çalışma kitabı yükleyin.",
    )

if uploaded_file is None:
    st.info("Başlamak için sol taraftan bir Excel dosyası yükleyin.")
    st.markdown(
        """
        **Bu uygulamada:**
        - X ekseni olarak bir süre/zaman sütunu seçebilirsiniz.
        - İstediğiniz sayıda veri sütununu aynı grafiğe ekleyebilirsiniz.
        - Her veri serisini ayrı bir Y eksenine yerleştirebilirsiniz.
        - Eksen aralıklarını manuel belirleyebilir ve grafiği yakınlaştırabilirsiniz.
        """
    )
    st.stop()

try:
    excel_file = pd.ExcelFile(uploaded_file)
    sheet_name = st.sidebar.selectbox("Çalışma sayfası", excel_file.sheet_names)
    df = pd.read_excel(excel_file, sheet_name=sheet_name)
except Exception as exc:
    st.error(f"Excel dosyası okunamadı: {exc}")
    st.stop()

if df.empty or len(df.columns) == 0:
    st.error("Seçilen çalışma sayfasında veri bulunamadı.")
    st.stop()

# Sütun isimlerini arayüzde ayırt edilebilir tut.
columns = [str(c) for c in df.columns]
if len(set(columns)) != len(columns):
    st.warning("Excel dosyasında tekrarlanan sütun isimleri var. Mümkünse sütun adlarını benzersiz yapın.")

# DataFrame sütunlarını string isimlerle yeniden adlandır.
df.columns = columns

st.sidebar.header("2. Grafik verileri")
time_col = st.sidebar.selectbox(
    "X ekseni – süre/zaman sütunu",
    options=columns,
    index=0,
)

candidate_y = [c for c in columns if c != time_col]
selected_y = st.sidebar.multiselect(
    "Grafiğe eklenecek Y sütunları",
    options=candidate_y,
    default=candidate_y[: min(2, len(candidate_y))],
    help="Birden fazla sütun seçebilirsiniz.",
)

if not selected_y:
    st.warning("Grafik oluşturmak için en az bir Y sütunu seçin.")
    st.stop()

st.sidebar.header("3. Görünüm")
chart_title = st.sidebar.text_input("Grafik başlığı", "Zamana bağlı ölçümler")
x_title = st.sidebar.text_input("X ekseni başlığı", time_col)
show_markers = st.sidebar.checkbox("Veri noktalarını göster", value=False)
line_width = st.sidebar.slider("Çizgi kalınlığı", 1, 6, 2)
height = st.sidebar.slider("Grafik yüksekliği (px)", 500, 1200, 850, step=50)
show_rangeslider = st.sidebar.checkbox("Alt zaman aralığı kaydırıcısını göster", value=False)

st.subheader("Sütun ve eksen ayarları")
st.caption(
    "Grafik alanını geniş tutmak için seriler başlangıçta aynı Y eksenini paylaşır. "
    "Farklı ölçekteki serileri sağ Y eksenine veya gerektiğinde 3./4. eksene taşıyabilirsiniz."
)

# Eksen konfigürasyonlarını topla.
series_settings = {}
axis_labels = {}
axis_ranges = {}
axis_scales = {}

with st.container(border=True):
    for i, col in enumerate(selected_y, start=1):
        with st.expander(f"Seri {i}: {col}", expanded=(i <= 3)):
            a, b, c = st.columns([1.2, 1, 1])
            with a:
                axis_no = st.number_input(
                    f"Y ekseni numarası – {col}",
                    min_value=1,
                    max_value=min(4, max(1, len(selected_y))),
                    value=1,
                    step=1,
                    key=f"axis_{i}_{col}",
                    help="Aynı numarayı seçen seriler aynı Y eksenini paylaşır.",
                )
            with b:
                axis_title = st.text_input(
                    f"Eksen adı – {col}",
                    value=col,
                    key=f"axis_title_{i}_{col}",
                )
            with c:
                scale = st.selectbox(
                    f"Ölçek – {col}",
                    ["Doğrusal", "Logaritmik"],
                    key=f"scale_{i}_{col}",
                )

            use_manual = st.checkbox(
                f"{col}: Y ekseni aralığını elle belirle",
                value=False,
                key=f"manual_{i}_{col}",
            )
            manual_range = None
            if use_manual:
                r1, r2 = st.columns(2)
                with r1:
                    ymin = st.number_input(
                        f"{col} minimum",
                        value=0.0,
                        key=f"ymin_{i}_{col}",
                    )
                with r2:
                    ymax = st.number_input(
                        f"{col} maksimum",
                        value=100.0,
                        key=f"ymax_{i}_{col}",
                    )
                if ymax <= ymin:
                    st.error(f"{col}: maksimum değer minimum değerden büyük olmalı.")
                else:
                    manual_range = [float(ymin), float(ymax)]

            series_settings[col] = {
                "axis": int(axis_no),
                "axis_title": axis_title.strip() or f"Y ekseni {axis_no}",
                "scale": scale,
                "range": manual_range,
            }

# Her eksen numarası için tek bir konfigürasyon oluştur.
for col, settings in series_settings.items():
    n = settings["axis"]
    if n not in axis_labels:
        axis_labels[n] = settings["axis_title"]
        axis_scales[n] = settings["scale"]
        axis_ranges[n] = settings["range"]
    else:
        # Paylaşılan eksende ilk serinin ayarları esas alınır.
        if axis_scales[n] != settings["scale"]:
            st.warning(
                f"Y ekseni {n} paylaşılıyor ancak serilerde farklı ölçekler seçilmiş. "
                "Bu eksende ilk serinin ölçeği kullanılacak."
            )
        if axis_ranges[n] is None and settings["range"] is not None:
            axis_ranges[n] = settings["range"]

# X verisini gerçek zaman eksenine dönüştür.
x_raw = df[time_col]
x_values = x_raw.copy()
x_is_datetime = False
x_is_duration = False

if pd.api.types.is_datetime64_any_dtype(x_raw):
    x_is_datetime = True
elif pd.api.types.is_timedelta64_dtype(x_raw):
    x_values = x_raw.dt.total_seconds()
    x_is_duration = True
elif pd.api.types.is_numeric_dtype(x_raw):
    # Sayısal süre sütunları zaten sayısal eksen olarak kullanılır.
    x_values = pd.to_numeric(x_raw, errors="coerce")
else:
    as_text = x_raw.astype("string").str.strip()
    valid_original = x_raw.notna().sum()

    # ISO 8601 süre formatı: P0DT0H0M6.25S, PT6.25S, PT1M2S vb.
    # Bu format tarih değil, geçen süre ifade eder.
    iso_pattern = re.compile(
        r"^P(?:(?P<days>\d+(?:\.\d+)?)D)?"
        r"(?:T(?:(?P<hours>\d+(?:\.\d+)?)H)?"
        r"(?:(?P<minutes>\d+(?:\.\d+)?)M)?"
        r"(?:(?P<seconds>\d+(?:\.\d+)?)S)?)?$",
        re.IGNORECASE,
    )

    def iso_duration_to_seconds(value):
        if pd.isna(value):
            return float("nan")
        match = iso_pattern.match(str(value).strip())
        if not match:
            return float("nan")
        parts = match.groupdict()
        return (
            float(parts["days"] or 0) * 86400
            + float(parts["hours"] or 0) * 3600
            + float(parts["minutes"] or 0) * 60
            + float(parts["seconds"] or 0)
        )

    iso_seconds = as_text.map(iso_duration_to_seconds)
    if valid_original > 0 and iso_seconds.notna().sum() / valid_original >= 0.8:
        x_values = iso_seconds.astype(float)
        x_is_duration = True
    else:
        # ISO süre değilse, önce HH:MM:SS gibi süreleri dene.
        td = pd.to_timedelta(as_text, errors="coerce")
        if valid_original > 0 and td.notna().sum() / valid_original >= 0.8:
            x_values = td.dt.total_seconds()
            x_is_duration = True
        else:
            # Son seçenek: tarih/saat metni.
            parsed = pd.to_datetime(as_text, errors="coerce")
            if valid_original > 0 and parsed.notna().sum() / valid_original >= 0.8:
                x_values = parsed
                x_is_datetime = True
            else:
                # Sayısal metinleri sayıya çevir; başarısız olanları NaN bırak.
                numeric = pd.to_numeric(as_text, errors="coerce")
                if valid_original > 0 and numeric.notna().sum() / valid_original >= 0.8:
                    x_values = numeric

if x_is_duration:
    x_title = f"{x_title} (saniye)"

# Plotly grafiği oluştur.
fig = go.Figure()
axis_numbers = sorted(axis_labels.keys())
if not axis_numbers:
    st.error("Geçerli Y ekseni ayarı bulunamadı.")
    st.stop()

# En fazla dört eksen desteklenir. Birinci/üçüncü eksen solda,
# ikinci/dördüncü eksen sağda konumlanır. Varsayılan olarak tüm seriler
# tek eksende başladığı için grafik alanı gereksiz yere daralmaz.
left_count = sum(1 for n in axis_numbers if n % 2 == 1)
right_count = sum(1 for n in axis_numbers if n % 2 == 0)
left_margin = 105 if left_count <= 1 else 155
right_margin = 105 if right_count <= 1 else 155

for col, settings in series_settings.items():
    y = pd.to_numeric(df[col], errors="coerce")
    valid = x_values.notna() & y.notna()
    if valid.sum() == 0:
        st.warning(f"'{col}' sütununda çizilebilecek sayısal veri bulunamadı.")
        continue

    n = settings["axis"]
    trace_axis = "y" if n == 1 else f"y{n}"
    # Pandas / NumPy özel tiplerini Plotly'nin güvenle serileştireceği
    # standart Python değerlerine dönüştür.
    x_clean = x_values.loc[valid]
    y_clean = y.loc[valid]

    if pd.api.types.is_datetime64_any_dtype(x_clean):
        x_plot = x_clean.dt.to_pydatetime().tolist()
    elif pd.api.types.is_numeric_dtype(x_clean):
        x_plot = pd.to_numeric(x_clean, errors="coerce").astype(float).tolist()
    else:
        # Excel'den gelen datetime.time, Period veya diğer object türleri
        # JSON serileştirme hatasına yol açmasın.
        x_plot = x_clean.map(
            lambda value: value.isoformat() if hasattr(value, "isoformat")
            else str(value)
        ).tolist()

    y_plot = pd.to_numeric(y_clean, errors="coerce").astype(float).tolist()

    fig.add_trace(
        go.Scatter(
            x=x_plot,
            y=y_plot,
            mode="lines+markers" if show_markers else "lines",
            name=str(col),
            yaxis=trace_axis,
            line={"width": int(line_width)},
            marker={"size": 5},
            hovertemplate=(
                f"<b>{col}</b><br>"
                "%{x}<br>"
                "%{y}<extra></extra>"
            ),
        )
    )

# Geniş ve dengeli çizim alanı. Ek eksenler Plotly autoshift ile
# aynı tarafta birbirinden uzaklaştırılır; eksen sayısı arttıkça alan
# gereksiz yere daraltılmaz.
domain_left, domain_right = 0.10, 0.90

layout_axes = {}
for n in axis_numbers:
    side = "left" if n % 2 == 1 else "right"
    axis_key = "yaxis" if n == 1 else f"yaxis{n}"

    axis_config = {
        "title": {"text": axis_labels[n], "standoff": 8},
        "side": side,
        "showgrid": (n == 1),
        "zeroline": False,
        "automargin": True,
        "anchor": "free",
        "position": 0.0 if side == "left" else 1.0,
        "overlaying": "y" if n != 1 else None,
        "type": "log" if axis_scales[n] == "Logaritmik" else "linear",
    }
    if n != 1:
        axis_config["autoshift"] = True
    if axis_ranges[n] is not None:
        axis_config["range"] = axis_ranges[n]
    layout_axes[axis_key] = axis_config

fig.update_layout(
    title=chart_title,
    xaxis={
        "title": x_title,
        "domain": [domain_left, domain_right],
        "showgrid": True,
        "rangeslider": {"visible": show_rangeslider},
    },
    height=height,
    margin={"l": left_margin, "r": right_margin, "t": 105, "b": 85},
    hovermode="x unified",
    legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
    dragmode="zoom",
    **layout_axes,
)

st.subheader("Grafik")
st.caption("Yakınlaştırmak için grafikte bir alanı sürükleyerek seçin. Kaydırmak için pan aracını, başlangıç görünümüne dönmek için Autoscale düğmesini kullanın. Fare tekerleğiyle zoom da açıktır.")
st.plotly_chart(
    fig,
    use_container_width=True,
    config={
        "scrollZoom": True,
        "displaylogo": False,
        "responsive": True,
        "modeBarButtonsToAdd": ["drawrect", "eraseshape"],
    },
)

with st.expander("Veri tablosunu görüntüle"):
    st.dataframe(df[[time_col] + selected_y], use_container_width=True, height=300)

# Seçili sütunları CSV olarak indirme.
export_df = df[[time_col] + selected_y].copy()
csv_bytes = export_df.to_csv(index=False).encode("utf-8-sig")
st.download_button(
    "Seçili verileri CSV olarak indir",
    data=csv_bytes,
    file_name="secili_grafik_verileri.csv",
    mime="text/csv",
)
