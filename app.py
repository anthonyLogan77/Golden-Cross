import streamlit as st
import yfinance as yf
import pandas as pd
import FinanceDataReader as fdr
import re
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# --- 0. 페이지 설정 및 타이틀 ---
st.set_page_config(page_title="Golden Cross", layout="wide")
st.title("📈 Golden Cross")
st.caption("국내 우량 배당주 스윙 투자 및 기업 펀더멘털 종합 분석")

# 세션 상태 초기화
if 'selected_ticker' not in st.session_state:
    st.session_state.selected_ticker = None
if 'search_results' not in st.session_state:
    st.session_state.search_results = []

# --- 1. 추천 종목 데이터 (섹터별 우량 배당주) ---
RECOMMENDED_STOCKS = {
    "금융/증권": [
        {"name": "삼성증권", "code": "016360.KS"},
        {"name": "NH투자증권", "code": "005940.KS"},
        {"name": "키움증권", "code": "039490.KS"},
        {"name": "한국금융지주", "code": "071050.KS"},
    ],
    "식품/음료": [
        {"name": "KT&G", "code": "033780.KS"},
        {"name": "하이트진로", "code": "000080.KS"},
        {"name": "대상", "code": "001680.KS"},
        {"name": "빙그레", "code": "005180.KS"},
        {"name": "오리온홀딩스", "code": "001800.KS"},
    ],
    "자동차": [
        {"name": "현대차", "code": "005380.KS"},
        {"name": "기아", "code": "000270.KS"},
    ],
    "반도체/IT": [
        {"name": "삼성전자", "code": "005930.KS"},
        {"name": "SK하이닉스", "code": "000660.KS"},
    ],
    "산업재/소재": [
        {"name": "포스코인터내셔널", "code": "047050.KS"},
        {"name": "한일시멘트", "code": "300720.KS"},
        {"name": "TKG휴켐스", "code": "069260.KS"},
    ],
    "통신": [
        {"name": "SK텔레콤", "code": "017670.KS"},
        {"name": "KT", "code": "030200.KS"},
    ],
}

# --- 2. 유틸리티 함수 ---
@st.cache_data(ttl=3600)
def load_korean_stocks():
    try:
        df = fdr.StockListing('KRX')
        return df[['Code', 'Name', 'Market']].dropna()
    except Exception:
        return pd.DataFrame()

def format_number(num):
    if pd.isna(num): return "-"
    if isinstance(num, (int, float)):
        if abs(num) >= 1_0000_0000_0000:
            return f"{num/1_0000_0000_0000:.1f}조"
        elif abs(num) >= 1_0000_0000:
            return f"{num/1_0000_0000:.1f}억"
        else:
            return f"{num:,.0f}"
    return str(num)

def calculate_rsi(series, period=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0).rolling(window=period).mean()
    loss = -delta.where(delta < 0, 0).rolling(window=period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

krx_df = load_korean_stocks()

# --- 3. 추천 종목 섹션 ---
st.subheader("⭐ 현재 추천 우량 배당주")
st.write("업종 섹터를 선택하면 해당 섹터의 대표 우량주를 확인할 수 있습니다. 종목을 클릭하면 바로 분석이 시작됩니다.")

sector = st.selectbox("업종 섹터 선택", list(RECOMMENDED_STOCKS.keys()))

cols = st.columns(len(RECOMMENDED_STOCKS[sector]))
for idx, stock in enumerate(RECOMMENDED_STOCKS[sector]):
    with cols[idx]:
        if st.button(stock["name"], key=f"rec_{stock['code']}", use_container_width=True):
            st.session_state.selected_ticker = stock["code"]
            st.session_state.search_results = []
            st.rerun()

st.divider()

# --- 4. 기업 검색 섹션 ---
st.subheader("🔍 기업 직접 검색")
company_name = st.text_input("회사명 입력 (예: 삼성, 현대, KT)", label_visibility="collapsed")

if st.button("검색하기") and company_name:
    with st.spinner('기업을 찾는 중...'):
        results = []
        query = company_name.strip()
        
        if not krx_df.empty:
            matched_kr = krx_df[krx_df['Name'].str.contains(query, case=False, na=False)]
            for _, row in matched_kr.iterrows():
                suffix = ".KS" if row['Market'] == 'KOSPI' else ".KQ"
                results.append({'symbol': f"{row['Code']}{suffix}", 'name': row['Name'], 'exchange': row['Market']})
        
        results.sort(key=lambda x: (0 if x['name'].lower().startswith(query.lower()) else 1, len(x['name'])))
        st.session_state.search_results = results
        st.session_state.selected_ticker = None 

if st.session_state.search_results:
    options = [f"{r['name']} ({r['symbol']}) [{r['exchange']}]" for r in st.session_state.search_results]
    selected_option = st.selectbox("검색 결과에서 종목을 선택하세요:", options)
    if selected_option:
        match = re.search(r'\((.*?)\)', selected_option)
        if match:
            st.session_state.selected_ticker = match.group(1)

st.divider()

# --- 5. 12개 항목 종합 분석 리포트 출력 ---
if st.session_state.selected_ticker:
    ticker = st.session_state.selected_ticker
    
    with st.spinner('종합 분석 데이터를 불러오는 중입니다...'):
        stock = yf.Ticker(ticker)
        info = stock.info
        
        # 데이터 수집 (차트를 위해 2년치 데이터 수집)
        try:
            income_annual = stock.income_stmt
            income_quarter = stock.quarterly_income_stmt
        except:
            income_annual, income_quarter = pd.DataFrame(), pd.DataFrame()
            
        try:
            price_df = yf.download(ticker, period="2y", progress=False, multi_level_index=False)
            if isinstance(price_df, pd.Series): price_df = price_df.to_frame()
        except:
            price_df = pd.DataFrame()

        # 재무 데이터 추출
        rev_annual = income_annual.loc['Total Revenue'].dropna().iloc[::-1] if not income_annual.empty and 'Total Revenue' in income_annual.index else pd.Series()
        op_annual = income_annual.loc['Operating Income'].dropna().iloc[::-1] if not income_annual.empty and 'Operating Income' in income_annual.index else pd.Series()
        net_annual = income_annual.loc['Net Income'].dropna().iloc[::-1] if not income_annual.empty and 'Net Income' in income_annual.index else pd.Series()
        
        rev_q = income_quarter.loc['Total Revenue'].dropna().iloc[::-1] if not income_quarter.empty and 'Total Revenue' in income_quarter.index else pd.Series()
        op_q = income_quarter.loc['Operating Income'].dropna().iloc[::-1] if not income_quarter.empty and 'Operating Income' in income_quarter.index else pd.Series()

        # 주가 추세 (골든크로스) 및 지표 계산
        is_golden_cross = False
        latest_rsi = 50
        if not price_df.empty and len(price_df) > 20:
            price_df['MA5'] = price_df['Close'].rolling(window=5).mean()
            price_df['MA20'] = price_df['Close'].rolling(window=20).mean()
            price_df['MA60'] = price_df['Close'].rolling(window=60).mean()
            price_df['MA120'] = price_df['Close'].rolling(window=120).mean()
            price_df['RSI'] = calculate_rsi(price_df['Close'])
            
            latest = price_df.iloc[-1]
            is_golden_cross = latest['MA5'] > latest['MA20']
            latest_rsi = latest['RSI']

        # --- 화면 출력 시작 ---
        st.header(f"📊 {info.get('longName', ticker)} ({ticker}) 종합 분석 리포트")
        
        # 📉 [추가된 차트 섹션] 기술적 분석 차트
        st.subheader("📉 기술적 분석 차트 (가격/이동평균선/RSI)")
        if not price_df.empty:
            # 서브플롯 생성 (위: 주가+이평선, 아래: RSI)
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True, 
                                vertical_spacing=0.03, row_heights=[0.7, 0.3],
                                subplot_titles=("가격 및 이동평균선", "RSI (14일)"))
            
            # 1. 캔들스틱 차트
            fig.add_trace(go.Candlestick(x=price_df.index,
                                         open=price_df['Open'], high=price_df['High'],
                                         low=price_df['Low'], close=price_df['Close'],
                                         name="주가"), row=1, col=1)
            
            # 2. 이동평균선 추가
            fig.add_trace(go.Scatter(x=price_df.index, y=price_df['MA5'], line=dict(color='blue', width=1), name="5일선"), row=1, col=1)
            fig.add_trace(go.Scatter(x=price_df.index, y=price_df['MA20'], line=dict(color='orange', width=1.5), name="20일선"), row=1, col=1)
            fig.add_trace(go.Scatter(x=price_df.index, y=price_df['MA60'], line=dict(color='green', width=1), name="60일선"), row=1, col=1)
            fig.add_trace(go.Scatter(x=price_df.index, y=price_df['MA120'], line=dict(color='red', width=1), name="120일선"), row=1, col=1)
            
            # 3. RSI 차트 추가
            fig.add_trace(go.Scatter(x=price_df.index, y=price_df['RSI'], line=dict(color='purple', width=1.5), name="RSI"), row=2, col=1)
            
            # 4. RSI 기준선 (30, 70) 추가
            fig.add_hline(y=70, line_dash="dash", line_color="red", row=2, col=1, annotation_text="과매수(70)")
            fig.add_hline(y=30, line_dash="dash", line_color="blue", row=2, col=1, annotation_text="과매도(30)")
            
            # 5. 레이아웃 설정
            fig.update_layout(
                height=600,
                xaxis_rangeslider_visible=False,
                margin=dict(l=20, r=20, t=40, b=20),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
            )
            fig.update_yaxes(title_text="가격", row=1, col=1)
            fig.update_yaxes(title_text="RSI", range=[0, 100], row=2, col=1)
            
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("차트를 그릴 주가 데이터가 부족합니다.")

        st.divider()

        # 1. 기업 개요 및 핵심 사업
        st.subheader("1. 기업 개요 및 핵심 사업")
        st.write(f"**섹터/산업:** {info.get('sector', '정보 없음')} / {info.get('industry', '정보 없음')}")
        st.write(f"**주요 사업 요약:** {info.get('longBusinessSummary', '요약 정보가 없습니다.')[:500]}...")
        st.write(f"**시가총액:** {format_number(info.get('marketCap'))}")
        
        # 2. 최근 실적 변화
        st.subheader("2. 최근 실적 변화")
        c1, c2 = st.columns(2)
        with c1:
            st.write("**연간 매출 및 영업이익 추이**")
            if not rev_annual.empty:
                df_fin = pd.DataFrame({'매출': rev_annual, '영업이익': op_annual})
                st.bar_chart(df_fin)
            else:
                st.info("연간 데이터 부족")
        with c2:
            st.write("**최근 분기 실적 추이 (매출/영업이익)**")
            if not rev_q.empty:
                df_q = pd.DataFrame({'분기매출': rev_q, '분기영업이익': op_q})
                st.bar_chart(df_q)
            else:
                st.info("분기 데이터 부족")
                
        # 3. 실적 개선의 핵심 원인
        st.subheader("3. 실적 개선의 핵심 원인 (정량적 추론)")
        if len(rev_annual) >= 2 and len(op_annual) >= 2:
            rev_growth = (rev_annual.iloc[-1] - rev_annual.iloc[-2]) / abs(rev_annual.iloc[-2]) * 100 if rev_annual.iloc[-2] != 0 else 0
            op_margin = (op_annual.iloc[-1] / rev_annual.iloc[-1]) * 100 if rev_annual.iloc[-1] != 0 else 0
            st.write(f"- 최근 매출 성장률: **{rev_growth:.1f}%** / 영업이익률: **{op_margin:.1f}%**")
            if rev_growth > 10: st.success("매출 외형이 큰 폭으로 성장하며 수요 회복세가 뚜렷합니다.")
            if op_margin > 10: st.success("영업이익률이 두 자릿수를 기록하며 수익성 개선이 확인됩니다.")
        else:
            st.info("실적 추이를 계산할 데이터가 부족합니다.")
            
        # 4. 신규 사업과 성장 동력
        st.subheader("4. 신규 사업과 성장 동력")
        summary = info.get('longBusinessSummary', '')
        if summary:
            st.write(f"기업 개요를 바탕으로 유추한 성장 동력: {info.get('industry', '')} 산업 내 신규 기술 도입 및 시장 확장 가능성.")
        else:
            st.write("상세 사업 설명이 부족하여 신규 성장 동력 분석이 제한됩니다.")
            
        # 5. 산업 환경 및 경쟁력
        st.subheader("5. 산업 환경 및 경쟁력")
        st.write(f"- **산업 성장 전망:** {info.get('industry', '해당 산업')} 내 경쟁 심화 및 기술 변화 모니터링 필요")
        st.write(f"- **기업 경쟁력 지표:** ROE(자기자본이익률) {info.get('returnOnEquity', 0)*100:.1f}% / 마진 {info.get('profitMargins', 0)*100:.1f}%")
        
        # 6. 재무 안정성과 위험 요인
        st.subheader("6. 재무 안정성과 위험 요인")
        debt_to_equity = info.get('debtToEquity', 0)
        current_ratio = info.get('currentRatio', 0)
        st.write(f"- **부채비율:** {debt_to_equity:.1f}% (낮을수록 안정적)")
        st.write(f"- **유동비율:** {current_ratio:.2f} (1.5 이상이면 양호)")
        if debt_to_equity > 150: st.warning("부채비율이 다소 높아 재무 위험 관리가 필요합니다.")
        
        # 7. 밸류에이션
        st.subheader("7. 밸류에이션 (Valuation)")
        v1, v2, v3, v4 = st.columns(4)
        v1.metric("PER", f"{info.get('trailingPE', 0):.2f}" if info.get('trailingPE') else "-")
        v2.metric("PBR", f"{info.get('priceToBook', 0):.2f}" if info.get('priceToBook') else "-")
        v3.metric("PSR", f"{info.get('priceToSalesTrailing12Months', 0):.2f}" if info.get('priceToSalesTrailing12Months') else "-")
        v4.metric("EV/EBITDA", f"{info.get('enterpriseToEbitda', 0):.2f}" if info.get('enterpriseToEbitda') else "-")
        
        # 8. 추세전환 단계
        st.subheader("8. 추세전환 단계")
        stage = "판단 불가"
        if is_golden_cross:
            if len(rev_q) >= 2 and rev_q.iloc[-1] > rev_q.iloc[-2]:
                stage = "4단계: 실적 개선 가속화"
            else:
                stage = "3단계: 실적 회복 및 사업 변화 확인"
        else:
            if len(rev_q) >= 2 and rev_q.iloc[-1] > rev_q.iloc[-2]:
                stage = "2단계: 실적 바닥 형성 징후"
            else:
                stage = "1단계: 실적 악화 지속 또는 횡보"
        st.info(f"**현재 단계:** {stage} (현재 RSI: {latest_rsi:.1f})")
        
        # 9. 종합 점수와 평가 근거
        st.subheader("9. 종합 점수와 평가 근거")
        score = 0
        score += 30 if is_golden_cross else 0
        if len(rev_annual) >= 2 and rev_annual.iloc[-1] > rev_annual.iloc[-2]: score += 20
        if debt_to_equity < 100: score += 20
        if 0 < info.get('returnOnEquity', 0) < 1: score += 30
        
        st.progress(score / 100)
        st.write(f"**총점: {score}점 / 100점**")
        
        # 10. 향후 확인해야 할 지표
        st.subheader("10. 향후 확인해야 할 지표")
        st.write("- 다음 분기 실적 발표 시 매출 성장률(YoY) 및 영업이익률 유지 여부")
        st.write("- 신규 수주 및 시장 점유율 변화")
        if latest_rsi < 30:
            st.write("- **기술적 지표:** RSI가 30 이하(과매도)를 벗어나 반등하는지 확인 (분할 매수 기회)")
        
        # 11. 투자 판단을 무효화할 조건
        st.subheader("11. 투자 판단을 무효화할 조건")
        st.write("- 골든크로스 붕괴 (5일선이 20일선을 다시 하향 돌파)")
        st.write("- 분기 영업이익이 전년 동기 대비 적자로 전환될 경우")
        
        # 12. 최종 결론
        st.subheader("12. 최종 결론")
        if score >= 60:
            st.success("✅ **긍정적:** 주가 추세전환 신호와 재무 개선이 동반되고 있어 추세 상승 가능성이 높습니다.")
        else:
            st.warning("⚠️ **중립/부정:** 주가 흐름은 개선되었으나, 펀더멘털(재무)의 추가 확인이 필요합니다.")
            
else:
    st.info("👆 추천 종목을 클릭하거나 기업을 검색하여 분석을 시작하세요.")