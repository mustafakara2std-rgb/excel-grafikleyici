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


def time_to_seconds(series):
    """Convert numeric seconds, ISO-8601 durations, HH:MM:SS or datetimes to seconds."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")

    # Excel/Pandas datetime column: elapsed seconds from the first valid timestamp.
    if pd.api.types.is_datetime64_any_dtype(series):
        dt = pd.to_datetime(series, errors="coerce")
        return (dt - dt.dropna().iloc[0]).dt.total_seconds() if dt.notna().any() else pd.Series(np.nan, index=series.index)

    text = series.astype("string").str.strip()
    # First try duration formats, including P0DT0H0M6.25S and HH:MM:SS.
    td = pd.to_timedelta(text, errors="coerce")
    if td.notna().sum() > 0:
        return pd.Series(td.dt.total_seconds(), index=series.index)

    # Fallback: timestamp strings; return elapsed seconds from first valid value.
    dt = pd.to_datetime(text, errors="coerce")
    if dt.notna().any():
        return (dt - dt.dropna().iloc[0]).dt.total_seconds()

    return pd.Series(np.nan, index=series.index)


def format_duration(seconds):
    if pd.isna(seconds):
        return "—"
    seconds = max(0, float(seconds))
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:05.2f}"
    return f"{minutes:02d}:{secs:05.2f}"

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
    ["Değişkenleri karşılaştır", "Koşula bağlı davranışı incele",
     "Değişim / ani hareket analizi", "Program Step süreleri"],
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

elif mode == "Değişim / ani hareket analizi":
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


else:
    st.subheader("Program Step değerleri hangi zaman aralıklarında görüldü?")
    st.write("Her Program Step değerinin başladığı ve bittiği zaman aralıklarını, her ziyarette ne kadar sürdüğünü ve toplamda kaç saniye sürdüğünü hesaplar.")

    left, right = st.columns(2)
    with left:
        time_col = st.selectbox("Zaman / süre sütunu", cols, key="step_time_col")
    with right:
        step_col = st.selectbox("Program Step sütunu", [c for c in cols if c != time_col], key="step_value_col")

    time_seconds = time_to_seconds(df[time_col])
    valid_time = time_seconds.notna()
    if valid_time.sum() < 2:
        st.error("Seçilen zaman sütunu saniyeye dönüştürülemedi veya en az iki geçerli zaman değeri yok. Süre sütununu (ör. P0DT0H0M6.25S, 00:00:06.25 veya saniye) seçin.")
    else:
        # Preserve Excel row order: each row's state is assumed to remain active
        # until the next recorded timestamp. The last row is assigned one median
        # sample interval because there is no following timestamp.
        work_df = pd.DataFrame({
            "Zaman (sn)": time_seconds,
            "Program Step": df[step_col].astype("string").fillna("(boş)").astype(str),
            "Excel satırı": np.arange(2, len(df) + 2)
        })
        work_df = work_df[work_df["Zaman (sn)"].notna()].copy()

        time_diffs = work_df["Zaman (sn)"].diff()
        positive_diffs = time_diffs[time_diffs > 0]
        if positive_diffs.empty:
            st.error("Zaman sütununda artan iki zaman değeri bulunamadı. Zaman verisini ve satır sırasını kontrol edin.")
        else:
            sample_interval = float(positive_diffs.median())
            # Non-monotonic timestamps cannot be safely assigned elapsed duration.
            if (time_diffs.dropna() < 0).any():
                st.warning("Zaman değerleri Excel satır sırasına göre geriye gidiyor. Süre hesabı için zaman sütununun artan sırada olduğundan emin olun.")

            work_df["Sonraki zaman (sn)"] = work_df["Zaman (sn)"].shift(-1)
            work_df["Satır süresi (sn)"] = work_df["Sonraki zaman (sn)"] - work_df["Zaman (sn)"]
            # Last sample duration estimate (normally about 0.5 seconds for 2 Hz data).
            work_df.loc[work_df.index[-1], "Satır süresi (sn)"] = sample_interval
            work_df["Satır süresi (sn)"] = work_df["Satır süresi (sn)"].clip(lower=0)

            # Create a new visit each time the step changes, even if it returns later.
            work_df["Ziyaret"] = work_df["Program Step"].ne(work_df["Program Step"].shift()).cumsum()
            visits = work_df.groupby(["Ziyaret", "Program Step"], sort=False, dropna=False).agg(
                **{
                    "Başlangıç (sn)": ("Zaman (sn)", "first"),
                    "Bitiş (sn)": ("Zaman (sn)", "last"),
                    "Süre (sn)": ("Satır süresi (sn)", "sum"),
                    "İlk Excel satırı": ("Excel satırı", "first"),
                    "Son Excel satırı": ("Excel satırı", "last"),
                }
            ).reset_index(drop=True)

            # End time is exclusive: the next timestamp after the last sample in this visit.
            visit_end_map = work_df.groupby("Ziyaret", sort=False)["Sonraki zaman (sn)"].last()
            visits["Bitiş (sn)"] = [
                float(visit_end_map.iloc[i]) if pd.notna(visit_end_map.iloc[i])
                else float(visits.loc[i, "Bitiş (sn)"] + sample_interval)
                for i in range(len(visits))
            ]
            visits["Başlangıç"] = visits["Başlangıç (sn)"].map(format_duration)
            visits["Bitiş"] = visits["Bitiş (sn)"].map(format_duration)
            visits["Süre"] = visits["Süre (sn)"].map(format_duration)

            total_by_step = visits.groupby("Program Step", sort=False)["Süre (sn)"].sum().reset_index()
            total_by_step = total_by_step.rename(columns={"Süre (sn)": "Toplam süre (sn)"})
            total_by_step["Toplam süre"] = total_by_step["Toplam süre (sn)"].map(format_duration)
            total_by_step["Görülme sayısı"] = total_by_step["Program Step"].map(
                visits["Program Step"].value_counts(sort=False)
            ).fillna(0).astype(int)

            m1, m2, m3 = st.columns(3)
            m1.metric("Farklı Program Step", f"{work_df['Program Step'].nunique():,}")
            m2.metric("Step geçişi / ziyaret", f"{len(visits):,}")
            m3.metric("Tahmini örnekleme aralığı", f"{sample_interval:.3f} sn")

            st.markdown("#### Her Step'in toplam süresi")
            st.dataframe(
                total_by_step[["Program Step", "Görülme sayısı", "Toplam süre (sn)", "Toplam süre"]],
                use_container_width=True, hide_index=True
            )

            st.markdown("#### Step'in görüldüğü zaman aralıkları")
            st.caption("Aynı Step birden fazla kez görülürse her ziyaret ayrı satırda listelenir. Bitiş zamanı, bir sonraki Step'in başladığı zaman olarak gösterilir.")
            st.dataframe(
                visits[["Program Step", "Başlangıç", "Bitiş", "Süre", "Başlangıç (sn)", "Bitiş (sn)",
                        "Süre (sn)", "İlk Excel satırı", "Son Excel satırı"]],
                use_container_width=True, hide_index=True, height=420
            )

            # Timeline chart: one horizontal bar per contiguous step visit.
            timeline = visits.copy()
            timeline["Etiket"] = timeline["Program Step"].astype(str) + " (ziyaret " + (timeline.index + 1).astype(str) + ")"
            fig = go.Figure()
            for _, row in timeline.iterrows():
                fig.add_trace(go.Bar(
                    x=[row["Süre (sn)"]],
                    y=[row["Etiket"]],
                    base=[row["Başlangıç (sn)"]],
                    orientation="h",
                    name=str(row["Program Step"]),
                    hovertemplate=(
                        "Program Step: %{y}<br>Başlangıç: %{base:.3f} sn"
                        "<br>Süre: %{x:.3f} sn<extra></extra>"
                    ),
                    showlegend=False
                ))
            fig.update_layout(
                title="Program Step zaman çizelgesi",
                xaxis_title="Zaman (saniye)",
                yaxis_title="Program Step ziyareti",
                height=max(350, min(850, 32 * len(visits) + 150)),
                barmode="overlay"
            )
            st.plotly_chart(fig, use_container_width=True, config={"scrollZoom": True, "displaylogo": False})

            csv_visits = visits.to_csv(index=False).encode("utf-8-sig")
            csv_totals = total_by_step.to_csv(index=False).encode("utf-8-sig")
            d1, d2 = st.columns(2)
            d1.download_button("Zaman aralıklarını CSV indir", csv_visits,
                               "program_step_zaman_araliklari.csv", "text/csv")
            d2.download_button("Step toplam sürelerini CSV indir", csv_totals,
                               "program_step_toplam_sureleri.csv", "text/csv")

            st.info(
                f"Süre hesabı: Her satırdaki Program Step değeri, bir sonraki zaman kaydına kadar geçerli kabul edilir. "
                f"Son satır için ölçümlerin medyan zaman aralığı ({sample_interval:.3f} sn) eklenir. "
                "Bu yaklaşım, yaklaşık 2 satır/saniye veride son örneğin süresini de hesaba katar."
            )


st.divider()
st.caption("Not: Bu sayfa verideki davranışı betimsel olarak inceler. Korelasyon veya birlikte değişim, tek başına fiziksel neden-sonuç kanıtı değildir.")
