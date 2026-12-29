import re
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Veri Analizi", page_icon="🔎", layout="wide")

st.markdown("""
<style>
.block-container {max-width: 100%; padding: .8rem 1.2rem;}
[data-testid="stPlotlyChart"] {width:100%;}
</style>
""", unsafe_allow_html=True)

st.title("🔎 Veri Analizi ve Davranış İnceleme")
st.caption("Değişkenlerin birlikte nasıl hareket ettiğini, belirli koşullarda nasıl davrandığını ve olağan dışı değişimleri inceleyin.")

def numeric_series(series):
    return pd.to_numeric(series, errors="coerce")

def apply_condition(series, operator, value):
    s = numeric_series(series)
    if operator == ">":
        return s > value
    if operator == ">=":
        return s >= value
    if operator == "<":
        return s < value
    if operator == "<=":
        return s <= value
    if operator == "==":
        return s == value
    if operator == "!=":
        return s != value
    return pd.Series(False, index=series.index)

with st.sidebar:
    st.header("1. Excel dosyası")
    uploaded = st.file_uploader("Excel dosyasını yükle", type=["xlsx", "xls"])

if uploaded is None:
    st.info("Analize başlamak için sol taraftan Excel dosyanızı yükleyin.")
    st.markdown("""
    **Bu sayfada yapabilecekleriniz**
    - İki veya daha fazla değişkenin birlikte nasıl hareket ettiğini incelemek.
    - Bir veya birden fazla koşul altında başka değişkenlerin davranışını incelemek.
    - Değişkenlerin artış, azalış ve sabit kalma durumlarını saymak.
    - İsteğe bağlı olarak değişim büyüklüğüne göre olağan dışı noktaları bulmak.
    """)
    st.stop()

try:
    book = pd.ExcelFile(uploaded)
    with st.sidebar:
        sheet = st.selectbox("Çalışma sayfası", book.sheet_names)
    df = pd.read_excel(book, sheet_name=sheet)
except Exception as exc:
    st.error(f"Excel dosyası okunamadı: {exc}")
    st.stop()

if df.empty or len(df.columns) == 0:
    st.error("Seçilen çalışma sayfasında veri bulunamadı.")
    st.stop()

df.columns = [str(c) for c in df.columns]
cols = list(df.columns)
numeric_cols = [c for c in cols if numeric_series(df[c]).notna().sum() > 0]

if len(numeric_cols) < 2:
    st.error("Analiz için en az iki sayısal sütun bulunmalı.")
    st.stop()

mode = st.radio(
    "İnceleme türü",
    ["Değişkenleri karşılaştır", "Koşula bağlı davranışı incele", "Değişim / ani hareket analizi"],
    horizontal=True,
)

st.divider()

if mode == "Değişkenleri karşılaştır":
    st.subheader("Değişkenler birlikte nasıl hareket ediyor?")
    c1, c2 = st.columns(2)
    with c1:
        x_col = st.selectbox("X değişkeni", numeric_cols, index=0)
    y_options = [c for c in numeric_cols if c != x_col]
    with c2:
        y_cols = st.multiselect("Karşılaştırılacak Y değişkenleri", y_options, default=y_options[:1])

    if not y_cols:
        st.warning("En az bir Y değişkeni seçin.")
        st.stop()

    st.caption("Dağılım grafiğinde her nokta bir Excel satırıdır. X değişkeni ile Y değişkeninin aynı satırlardaki değerleri karşılaştırılır.")
    for y_col in y_cols:
        pair = pd.DataFrame({
            x_col: numeric_series(df[x_col]),
            y_col: numeric_series(df[y_col])
        }).dropna()
        if pair.empty:
            st.warning(f"{x_col} ve {y_col} için ortak sayısal veri bulunamadı.")
            continue

        corr = pair[x_col].corr(pair[y_col]) if len(pair) > 1 else np.nan
        a, b, c = st.columns(3)
        a.metric("Geçerli veri çifti", f"{len(pair):,}")
        b.metric("Korelasyon", "Hesaplanamadı" if pd.isna(corr) else f"{corr:.3f}")
        if len(pair) > 1:
            dx = pair[x_col].diff()
            dy = pair[y_col].diff()
            both_up = ((dx > 0) & (dy > 0)).sum()
            opposite = (((dx > 0) & (dy < 0)) | ((dx < 0) & (dy > 0))).sum()
            c.metric("Aynı yönde değişim", f"{both_up:,}")
        else:
            c.metric("Aynı yönde değişim", "—")

        # Plotly Express'in trendline="ols" seçeneği statsmodels gerektirir.
        # Ek bağımlılık oluşturmamak için doğrusal eğilimi NumPy ile hesaplıyoruz.
        fig = px.scatter(pair, x=x_col, y=y_col, title=f"{x_col} – {y_col}")
        if len(pair) >= 3 and pair[x_col].nunique() > 1:
            slope, intercept = np.polyfit(pair[x_col].to_numpy(), pair[y_col].to_numpy(), 1)
            x_line = np.linspace(pair[x_col].min(), pair[x_col].max(), 100)
            y_line = slope * x_line + intercept
            fig.add_trace(go.Scatter(
                x=x_line, y=y_line, mode="lines", name="Doğrusal eğilim",
                line=dict(dash="dash")
            ))
        fig.update_layout(height=570, dragmode="zoom")
        st.plotly_chart(fig, use_container_width=True, config={"scrollZoom": True, "displaylogo": False})

        if len(pair) > 1:
            st.write(
                f"Ardışık geçerli satırlarda iki değişkenin aynı yönde arttığı geçiş: **{both_up:,}**. "
                f"Zıt yönde hareket ettiği geçiş: **{opposite:,}**."
            )
            st.caption("Korelasyon birlikte değişimin doğrusal gücünü özetler; tek başına neden-sonuç ilişkisi göstermez.")

elif mode == "Koşula bağlı davranışı incele":
    st.subheader("Bir koşul sağlandığında diğer değişken ne yapıyor?")
    st.write("Örnek: Tambur devri 0'dan büyükken Water Level değişiyor mu? İstersen birden fazla koşulu aynı anda ekleyebilirsin.")

    count = st.number_input("Koşul sayısı", min_value=1, max_value=6, value=1, step=1)
    conditions = []
    for i in range(int(count)):
        st.markdown(f"**Koşul {i+1}**")
        c1, c2, c3 = st.columns([1.4, 1, 1])
        with c1:
            col = st.selectbox("Değişken", numeric_cols, key=f"cond_col_{i}")
        with c2:
            op = st.selectbox("Karşılaştırma", [">", ">=", "<", "<=", "==", "!="], key=f"cond_op_{i}")
        with c3:
            default = float(numeric_series(df[col]).dropna().median()) if numeric_series(df[col]).notna().any() else 0.0
            val = st.number_input("Değer", value=default, key=f"cond_val_{i}")
        conditions.append((col, op, float(val)))

    target_cols = st.multiselect(
        "Davranışı incelenecek değişken(ler)",
        [c for c in numeric_cols if c not in []],
        default=[c for c in numeric_cols if c not in [x[0] for x in conditions]][:1],
    )
    analyze = st.button("Koşulları analiz et", type="primary")

    if analyze:
        mask = pd.Series(True, index=df.index)
        for col, op, val in conditions:
            mask &= apply_condition(df[col], op, val)
        selected_count = int(mask.sum())
        total_count = len(df)
        m1, m2, m3 = st.columns(3)
        m1.metric("Koşulları sağlayan satır", f"{selected_count:,}")
        m2.metric("Toplam satır", f"{total_count:,}")
        m3.metric("Koşula uyan oran", f"%{(selected_count / total_count * 100):.2f}" if total_count else "—")

        if not target_cols:
            st.warning("En az bir incelenecek değişken seçin.")
        elif selected_count == 0:
            st.warning("Tanımlanan koşulları sağlayan satır bulunamadı.")
        else:
            st.markdown("**Uygulanan koşullar:** " + " ve ".join([f"`{c} {o} {v:g}`" for c, o, v in conditions]))
            for target in target_cols:
                values = numeric_series(df[target])
                # Bir değişim yalnızca iki ardışık satırın da koşulu sağlaması halinde
                # koşullu bölüme dahil edilir; böylece koşul dışındaki geçişler karışmaz.
                adjacent_valid = mask & mask.shift(1, fill_value=False)
                delta = values.diff().where(adjacent_valid)
                up = int((delta > 0).sum())
                down = int((delta < 0).sum())
                same = int((delta == 0).sum())
                changed = up + down
                x_axis = pd.Series(np.arange(len(df)), index=df.index)
                plot_df = pd.DataFrame({"Satır": x_axis, target: values, "Koşul": mask})
                plot_df = plot_df[plot_df["Koşul"]]
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=plot_df["Satır"].tolist(), y=plot_df[target].tolist(),
                                         mode="lines+markers", name=target))
                fig.update_layout(title=f"{target} – koşulun sağlandığı satırlar", height=430,
                                  xaxis_title="Excel satır sırası", yaxis_title=target, dragmode="zoom")
                st.plotly_chart(fig, use_container_width=True, config={"scrollZoom": True, "displaylogo": False})

                a, b, c, d = st.columns(4)
                a.metric("Artış", f"{up:,}")
                b.metric("Azalış", f"{down:,}")
                c.metric("Sabit", f"{same:,}")
                d.metric("Değişim sayısı", f"{changed:,}")
                if changed == 0 and same == 0:
                    st.info("Koşul altında ardışık iki uygun satır bulunmadı; değişim yönü hesaplanamadı.")
                else:
                    st.caption("Artış/azalış/sabit sayıları, koşulun arka arkaya iki satırda da sağlandığı geçişler üzerinden hesaplanır.")

            result = df.loc[mask, list(dict.fromkeys([c for c, _, _ in conditions] + target_cols))].copy()
            with st.expander("Koşulu sağlayan satırları görüntüle"):
                st.dataframe(result, use_container_width=True, height=350)
            st.download_button("Koşula uyan satırları CSV indir",
                               data=result.to_csv(index=False).encode("utf-8-sig"),
                               file_name="kosula_uyan_veriler.csv", mime="text/csv")

else:
    st.subheader("Bir değişken ne zaman ve ne kadar değişiyor?")
    target = st.selectbox("İncelenecek değişken", numeric_cols)
    threshold_enabled = st.checkbox("Ani değişim eşiği belirle")
    threshold = None
    if threshold_enabled:
        threshold = st.number_input("İki ardışık satır arasındaki en büyük kabul edilebilir mutlak değişim",
                                    min_value=0.0, value=5.0, step=0.5)
    values = numeric_series(df[target])
    delta = values.diff()
    result = pd.DataFrame({
        "Excel satırı": np.arange(1, len(df) + 1),
        "Değer": values,
        "Önceki satıra göre değişim": delta,
        "Değişim yönü": np.select([delta > 0, delta < 0, delta == 0],
                                  ["Artış", "Azalış", "Sabit"], default="İlk / eksik veri")
    })
    if threshold is not None:
        result["Eşik aşıldı"] = delta.abs() > threshold
        anomalies = result[result["Eşik aşıldı"] == True]
        st.metric("Eşik üstü değişim", f"{len(anomalies):,}")
        if not anomalies.empty:
            st.warning("Belirlediğiniz değişim eşiğini aşan satırlar bulundu.")
            st.dataframe(anomalies, use_container_width=True, height=300)
    up, down, same = int((delta > 0).sum()), int((delta < 0).sum()), int((delta == 0).sum())
    a, b, c = st.columns(3)
    a.metric("Artış", f"{up:,}")
    b.metric("Azalış", f"{down:,}")
    c.metric("Sabit", f"{same:,}")

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=result["Excel satırı"].tolist(), y=result["Değer"].tolist(),
                             mode="lines", name=target))
    fig.update_layout(title=f"{target} – satır sırasına göre değişim", height=550,
                      xaxis_title="Excel satır sırası", yaxis_title=target, dragmode="zoom")
    st.plotly_chart(fig, use_container_width=True, config={"scrollZoom": True, "displaylogo": False})
    with st.expander("Değişim tablosunu görüntüle"):
        st.dataframe(result, use_container_width=True, height=350)
    st.download_button("Değişim tablosunu CSV indir",
                       data=result.to_csv(index=False).encode("utf-8-sig"),
                       file_name="degisim_analizi.csv", mime="text/csv")

st.divider()
st.caption("Not: Bu sayfa verideki davranışı betimsel olarak inceler. Korelasyon veya birlikte değişim, tek başına fiziksel neden-sonuç kanıtı değildir.")
