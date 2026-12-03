import streamlit as st
import yfinance as yf
import pandas as pd
import re

st.set_page_config(page_title="주식 분석기", layout="centered")
st.title("📈 주가 추세전환 & 재무 스크리너")

# 세션 상태 초기화 (검색 결과와 선택된 종목 유지)
if 'search_results' not in st.session_state:
    st.session_state.search_results = []
if 'selected_ticker' not in st.session_state:
    st.session_state.selected_ticker = None

# --- 1. 회사명 검색 기능 ---
st.subheader("🔍 회사 검색")
company_name = st.text_input("회사명을 입력하세요 (예: 삼성전자, Apple, Tesla)")

if st.button("검색하기"):
    if company_name:
        with st.spinner('회사를 찾는 중...'):
            try:
                # Yahoo Finance 검색 API 사용
                search = yf.Search(company_name)
                quotes = search.quotes
                
                # 주식(EQUITY) 관련 결과만 필터링
                results = []
                for q in quotes:
                    if q.get('quoteType') == 'EQUITY':
                        results.append({
                            'symbol': q.get('symbol'),
                            'name': q.get('shortname', q.get('longname', '이름 없음')),
                            'exchange': q.get('exchange', '거래소 정보 없음')
                        })
                st.session_state.search_results = results
                # 검색할 때마다 기존 선택 초기화
                st.session_state.selected_ticker = None 
            except Exception as e:
                st.error(f"검색 중 오류가 발생했습니다: {e}")
    else:
        st.warning("회사명을 입력해주세요.")

# --- 2. 검색 결과 표시 및 선택 ---
if st.session_state.search_results:
    st.write(f"**검색 결과 {len(st.session_state.search_results)}건**")
    
    # 드롭다운 메뉴 구성 (회사명, 티커, 거래소 표시)
    options = [
        f"{r['name']} ({r['symbol']}) - {r['exchange']}" 
        for r in st.session_state.search_results
    ]
    
    selected_option = st.selectbox("분석할 회사를 선택하세요:", options)
    
    if selected_option:
        # 선택된 문자열에서 티커(괄호 안의 영문/숫자)만 추출
        match = re.search(r'\((.*?)\)', selected_option)
        if match:
            st.session_state.selected_ticker = match.group(1)
            st.success(f"✅ 선택된 종목 코드: **{st.session_state.selected_ticker}**")
elif company_name and not st.session_state.search_results:
    st.info("검색 결과가 없습니다. 회사명을 다시 확인해주세요.")

st.divider()

# --- 3. 분석 탭 (종목이 선택된 경우에만 활성화) ---
if st.session_state.selected_ticker:
    ticker = st.session_state.selected_ticker
    
    tab1, tab2 = st.tabs(["📉 추세전환 분석", "💰 재무정보 조회"])
    
    # [탭 1] 추세전환
    with tab1:
        if st.button("추세전환 확인", key="btn_price"):
            with st.spinner('데이터 로딩 중...'):
                df = yf.download(ticker, period="1y", progress=False)
                if df.empty:
                    st.error("주가 데이터가 없습니다.")
                else:
                    df['MA5'] = df['Close'].rolling(window=5).mean()
                    df['MA20'] = df['Close'].rolling(window=20).mean()
                    latest = df.iloc[-1]
                    
                    st.write(f"현재가: **{latest['Close'].iloc[0]:,.2f}**")
                    
                    if latest['MA5'].iloc[0] > latest['MA20'].iloc[0]:
                        st.success("✅ 현재 상승 추세입니다. (5일선 > 20일선)")
                    else:
                        st.warning("⚠️ 현재 하락 추세입니다. (5일선 < 20일선)")
                        
                    st.line_chart(df[['Close', 'MA5', 'MA20']].dropna())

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