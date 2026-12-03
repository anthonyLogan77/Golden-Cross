import streamlit as st
import yfinance as yf
import pandas as pd
import FinanceDataReader as fdr
import re

st.set_page_config(page_title="주식 분석기", layout="centered")
st.title("📈 주가 추세전환 & 재무 스크리너")

# 세션 상태 초기화
if 'search_results' not in st.session_state:
    st.session_state.search_results = []
if 'selected_ticker' not in st.session_state:
    st.session_state.selected_ticker = None

# --- 한국 주식 전체 목록 로드 (캐싱) ---
@st.cache_data(ttl=3600)
def load_korean_stocks():
    try:
        # KRX(한국거래소) 상장 종목 전체 조회
        df = fdr.StockListing('KRX')
        return df[['Code', 'Name', 'Market']].dropna()
    except Exception:
        return pd.DataFrame()

krx_df = load_korean_stocks()

# --- 1. 회사명 검색 기능 ---
st.subheader("🔍 회사 검색")
company_name = st.text_input("회사명을 입력하세요 (예: 삼성, Apple, Tesla)")

if st.button("검색하기"):
    if company_name:
        with st.spinner('회사를 찾는 중...'):
            results = []
            query = company_name.strip()
            
            # 1) 한국 주식 검색 (FinanceDataReader)
            if not krx_df.empty:
                # '삼성'만 입력해도 '삼성전자', '삼성화재' 등 모두 검색
                matched_kr = krx_df[krx_df['Name'].str.contains(query, case=False, na=False)]
                for _, row in matched_kr.iterrows():
                    suffix = ".KS" if row['Market'] == 'KOSPI' else ".KQ"
                    results.append({
                        'symbol': f"{row['Code']}{suffix}",
                        'name': row['Name'],
                        'exchange': row['Market'],
                        'type': 'KR'
                    })
            
            # 2) 미국/글로벌 주식 검색 (yfinance)
            try:
                search = yf.Search(query, max_results=10)
                for q in search.quotes:
                    if q.get('quoteType') == 'EQUITY':
                        symbol = q.get('symbol')
                        # 중복 방지
                        if not any(r['symbol'] == symbol for r in results):
                            results.append({
                                'symbol': symbol,
                                'name': q.get('shortname', q.get('longname', '이름 없음')),
                                'exchange': q.get('exchange', '거래소 정보 없음'),
                                'type': 'US'
                            })
            except Exception:
                pass 
            
            # 3) 검색 결과 정렬 (검색어로 시작하는 이름 우선, 이름 짧은 순)
            def sort_key(item):
                name_lower = item['name'].lower()
                query_lower = query.lower()
                starts_with = 0 if name_lower.startswith(query_lower) else 1
                return (starts_with, len(name_lower))
            
            results.sort(key=sort_key)
            
            st.session_state.search_results = results
            st.session_state.selected_ticker = None 
    else:
        st.warning("회사명을 입력해주세요.")

# --- 2. 검색 결과 표시 및 선택 ---
if st.session_state.search_results:
    st.write(f"**검색 결과 {len(st.session_state.search_results)}건**")
    
    options = [
        f"{r['name']} ({r['symbol']}) [{r['exchange']}]" 
        for r in st.session_state.search_results
    ]
    
    selected_option = st.selectbox("분석할 회사를 선택하세요:", options)
    
    if selected_option:
        match = re.search(r'\((.*?)\)', selected_option)
        if match:
            st.session_state.selected_ticker = match.group(1)
            st.success(f"✅ 선택된 종목 코드: **{st.session_state.selected_ticker}**")
elif company_name and not st.session_state.search_results:
    st.info("검색 결과가 없습니다. 회사명을 다시 확인해주세요.")

st.divider()

# --- 3. 분석 탭 ---
if st.session_state.selected_ticker:
    ticker = st.session_state.selected_ticker
    
    tab1, tab2 = st.tabs(["📉 추세전환 분석", "💰 재무정보 조회"])
    
    # [탭 1] 추세전환
    with tab1:
        if st.button("추세전환 확인", key="btn_price"):
            with st.spinner('데이터 로딩 중...'):
                # MultiIndex 오류 해결을 위한 옵션 추가
                df = yf.download(ticker, period="1y", progress=False, multi_level_index=False)
                
                if df.empty:
                    st.error("주가 데이터가 없습니다.")
                else:
                    if isinstance(df, pd.Series):
                        df = df.to_frame()
                    
                    if 'Close' not in df.columns:
                        st.error("데이터 형식이 올바르지 않습니다. (Close 컬럼 없음)")
                    else:
                        df['MA5'] = df['Close'].rolling(window=5).mean()
                        df['MA20'] = df['Close'].rolling(window=20).mean()
                        
                        latest_close = df['Close'].iloc[-1]
                        latest_ma5 = df['MA5'].iloc[-1]
                        latest_ma20 = df['MA20'].iloc[-1]
                        
                        st.write(f"현재가: **{latest_close:,.2f}**")
                        
                        if latest_ma5 > latest_ma20:
                            st.success("✅ 현재 상승 추세입니다. (5일선 > 20일선)")
                        else:
                            st.warning("⚠️ 현재 하락 추세입니다. (5일선 < 20일선)")
                        
                        chart_df = df[['Close', 'MA5', 'MA20']].dropna()
                        if not chart_df.empty:
                            st.line_chart(chart_df)
                        else:
                            st.info("차트를 그릴 데이터가 부족합니다.")

    # [탭 2] 재무정보
    with tab2:
        if st.button("재무정보 조회", key="btn_fin"):
            with st.spinner('재무제표 불러오는 중...'):
                stock = yf.Ticker(ticker)
                income = stock.income_stmt
                
                if income.empty:
                    st.error("재무 데이터를 가져올 수 없습니다.")
                else:
                    st.write("**📈 매출 및 이익 추이 (최근 연간 기준)**")
                    try:
                        rev = income.loc['Total Revenue'].dropna().iloc[::-1].head(4)
                        op = income.loc['Operating Income'].dropna().iloc[::-1].head(4)
                        net = income.loc['Net Income'].dropna().iloc[::-1].head(4)
                        
                        df_fin = pd.DataFrame({
                            '매출액': rev,
                            '영업이익': op,
                            '순이익': net
                        })
                        st.dataframe(df_fin, use_container_width=True)
                        st.bar_chart(df_fin)
                    except KeyError:
                        st.warning("손익계산서 항목을 일부 불러오지 못했습니다.")

                    st.write("**📊 주요 재무 비율 (최근 연도)**")
                    try:
                        latest_rev = rev.iloc[0]
                        latest_op = op.iloc[0]
                        latest_net = net.iloc[0]
                        
                        growth_rate = ((latest_rev - rev.iloc[1]) / abs(rev.iloc[1])) * 100 if len(rev) >= 2 and rev.iloc[1] != 0 else 0
                        op_margin = (latest_op / latest_rev) * 100 if latest_rev != 0 else 0
                        net_margin = (latest_net / latest_rev) * 100 if latest_rev != 0 else 0

                        col1, col2, col3 = st.columns(3)
                        col1.metric("매출 성장률 (YoY)", f"{growth_rate:.1f}%")
                        col2.metric("영업이익률", f"{op_margin:.1f}%")
                        col3.metric("순이익률", f"{net_margin:.1f}%")
                    except Exception:
                        st.info("일부 재무 비율을 계산할 수 없습니다.")
else:
    st.info("👆 먼저 회사를 검색하고 선택해주세요.")