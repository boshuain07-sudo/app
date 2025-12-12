import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# --- 主要計算函數 (修改退休後邏輯, 引入退休後報酬率) ---
def calculate_fire_path(
    starting_age,
    current_net_worth,
    annual_expense,
    withdrawal_rate,
    base_annual_saving,
    base_investment_return,
    base_inflation_rate,
    loan_rate,
    use_loan_for_retirement, # 新增參數：是否使用借債方式退休
    fire_investment_return, # 新增參數：退休後投資報酬率
    param_changes=None,
    max_simulation_age=80
):
    """
    計算 FIRE 財富路徑。
    退休前：合併計算。
    退休後：根據 use_loan_for_retirement 決定採用「資產提領」或「資產/債務分離滾動」。
    """

    data = []
    # 退休前，資產和淨值是合一的 (假設無債務)
    current_asset_nominal = current_net_worth
    current_debt_nominal = 0.0

    current_age = starting_age
    fire_age = None
    is_retired = False

    # 計算 FIRE 門檻 (以「現值」計算)
    # 這是 SWR (Safe Withdrawal Rate) 的核心：門檻 = 年支出 / 提領率
    fire_net_worth_target_current_value = annual_expense / (withdrawal_rate / 100)

    # 每年變動參數的預設值
    current_saving = base_annual_saving
    current_return = base_investment_return
    current_inflation = base_inflation_rate

    # 每年迴圈直到最大模擬年齡 (80 歲)
    while current_age <= max_simulation_age:

        # --- 檢查是否有參數變動 (工作階段) ---
        change_info = None
        if not is_retired and param_changes:
            for age, new_saving, new_return in param_changes:
                if current_age == age:
                    change_info = []
                    if new_saving is not None:
                        current_saving = new_saving
                        change_info.append(f"儲蓄變更為 {current_saving:,.0f} 元")
                    if new_return is not None:
                        current_return = new_return
                        change_info.append(f"報酬率變更為 {current_return}%")
                    change_info = "; ".join(change_info)

        # --- 通貨膨脹與 FIRE 門檻 ---
        # 計算名目值 (考慮通膨後的價值)
        inflation_factor = (1 + current_inflation / 100) ** (current_age - starting_age)
        annual_expense_nominal = annual_expense * inflation_factor
        fire_net_worth_target_nominal = fire_net_worth_target_current_value * inflation_factor

        # 計算當前的淨資產 (名目)
        current_net_worth_nominal = current_asset_nominal - current_debt_nominal

        # 退休狀態檢查 (淨資產達標)
        if not is_retired and current_net_worth_nominal >= fire_net_worth_target_nominal:
            fire_age = current_age
            is_retired = True
            change_info = (change_info + "; " if change_info else "") + f"達成 FIRE, 退休後報酬率改為 {fire_investment_return}%"


        # --- 資產與負債計算 ---

        # 退休前 (工作/儲蓄階段)
        if not is_retired:
            # 淨資產成長 = 淨資產 * (1 + 報酬率) + 年儲蓄
            net_worth_end = current_net_worth_nominal * (1 + current_return / 100)
            net_worth_end += current_saving

            # 紀錄 (工作階段)
            current_asset_nominal_for_record = current_net_worth_nominal
            current_debt_nominal_for_record = 0.0

            # 更新下一年的初始資產
            current_asset_nominal = net_worth_end
            current_debt_nominal = 0.0
            annual_transaction = current_saving # 紀錄年淨值變動額 (儲蓄)

        # 退休後 (FIRE 階段)
        else:
            # 退休後，將投資報酬率切換為退休後參數
            current_return = fire_investment_return

            # 模式 A: 貸款 FIRE 模式 (資產與債務分離滾動)
            if use_loan_for_retirement:

                # 1. 資產滾動 (只滾動正向資產，按退休後投資報酬率)
                asset_end = current_asset_nominal * (1 + current_return / 100)

                # 2. 負債計算 (利息 + 新增借款)
                # 每年新的借款額 = 當年的生活費用 + 累積債務的利息
                debt_interest_nominal = current_debt_nominal * (loan_rate / 100)
                new_loan_amount = annual_expense_nominal + debt_interest_nominal

                # 負債結束值 = 舊債 + 新借款 (已包含舊債利息)
                debt_end = current_debt_nominal + new_loan_amount

                # 淨值結束值 = 資產結束 - 負債結束
                net_worth_end = asset_end - debt_end

                # 紀錄 (貸款 FIRE)
                current_asset_nominal_for_record = current_asset_nominal
                current_debt_nominal_for_record = current_debt_nominal
                annual_transaction = -new_loan_amount # 借入的金額為負交易

                # 更新下一年的初始資產和負債
                current_asset_nominal = asset_end
                current_debt_nominal = debt_end

            # 模式 B: 傳統提領模式 (生活費從淨資產中扣除)
            else:

                # 1. 淨資產滾動 (按退休後投資報酬率)
                net_worth_after_growth = current_net_worth_nominal * (1 + current_return / 100)

                # 2. 扣除當年的生活費用
                net_worth_end = net_worth_after_growth - annual_expense_nominal

                # 紀錄 (傳統提領)
                current_asset_nominal_for_record = current_net_worth_nominal
                current_debt_nominal_for_record = 0.0
                annual_transaction = -annual_expense_nominal # 提領金額為負交易

                # 更新下一年的初始淨資產
                current_asset_nominal = net_worth_end
                current_debt_nominal = 0.0


        # ---------------------

        # 將該年的數據存入列表
        data.append({
            '年齡': current_age,
            # 記錄年初值
            '總資產淨值': current_asset_nominal_for_record,
            '總負債': current_debt_nominal_for_record,
            'FIRE 門檻': fire_net_worth_target_nominal,
            '是否退休': '是' if is_retired else '否',
            '淨資產 (名目)': current_net_worth_nominal, # 年初實際的淨值
            # 記錄年終值變動
            '年淨值變動額': net_worth_end - current_net_worth_nominal,
            '年支出/借款額': annual_expense_nominal,
            '變動資訊': change_info,
            '退休模式': '貸款 FIRE' if is_retired and use_loan_for_retirement else ('傳統提領' if is_retired else '工作儲蓄')
        })

        current_age += 1

    df = pd.DataFrame(data)
    return df, fire_age

# --- Streamlit UI 介面 (修改限制並新增勾選框) ---
st.set_page_config(layout="wide", page_title="FIRE 退休計算機 (雙圖表版)")

st.title("🔥 FIRE 退休計算機 (雙模式切換)")

# 側邊欄輸入
with st.sidebar:
    st.header("參數輸入")

    # 基礎參數
    col1, col2 = st.columns(2)
    starting_age = col1.number_input("🔢 當前年齡 (歲)", min_value=0, max_value=80, value=25)
    current_net_worth = col2.number_input("💰 現有資產淨值 (元)", min_value=0, value=200_000, step=10_000)

    annual_expense = st.number_input("支出/目標提領: 💵 初始每年支出 (元)", min_value=1, value=480_000, step=10_000)

    col3, col4 = st.columns(2)
    withdrawal_rate = col3.number_input("📉 提領率 (%)", min_value=0.001, max_value=100.0, value=4.0, step=0.1)

    st.markdown("---")
    st.header("工作/儲蓄階段參數")

    base_annual_saving = st.number_input("📈 每年儲蓄 (名目金額) (元)", min_value=0, value=360_000, step=10_000)

    col5, col6 = st.columns(2)
    base_investment_return = col5.number_input("📊 工作階段投資報酬率 (%)", min_value=0.0, max_value=30.0, value=8.0, step=0.1)
    base_inflation_rate = col6.number_input("💨 通貨膨脹率 (%)", min_value=0.0, max_value=30.0, value=3.0, step=0.1)

    st.markdown("---")
    st.header("退休後模式選擇與參數")

    # 退休後投資報酬率 (無論哪種模式都會使用)
    fire_investment_return = st.number_input("🚀 退休後投資報酬率 (%)", min_value=0.0, max_value=30.0, value=6.0, step=0.1)


    # 新增勾選框
    use_loan_for_retirement = st.checkbox(
        "啟用『貸款 FIRE』模式 (退休後借債支付生活費)",
        value=False, # 預設為 False (傳統提領)
        help="勾選：每年生活費透過借債支付，資產持續滾動。不勾選：每年生活費直接從資產中扣除 (傳統提領)。"
    )

    if use_loan_for_retirement:
        # 貸款參數 (僅在啟用貸款模式時顯示)
        loan_rate = st.number_input("🏦 貸款年利率 (%)", min_value=0.0, value=4.0, step=0.1)
        st.info("💡 **貸款 FIRE** 模式下，每年借款金額 = (當年的生活支出 + 累積債務利息)。")
    else:
        loan_rate = 0.0
        st.info("💡 **傳統提領** 模式下，每年提領金額 = 當年的生活支出，資產將扣除此費用。")

    st.markdown("---")
    st.header("參數變動設定 (多階段儲蓄/投資)")
    st.caption("僅影響 FIRE 達成前的**工作階段**，不影響退休後。")

    num_changes = st.number_input("要設定幾次參數變動？", min_value=0, max_value=5, value=0)
    param_changes = []

    for i in range(num_changes):
        st.subheader(f"第 {i+1} 次變動")

        col_c1, col_c2, col_c3 = st.columns(3)

        # 確保變動年齡大於起始年齡
        change_age = col_c1.number_input(f"變動開始年齡 (歲)", min_value=starting_age + 1, max_value=99, value=starting_age + 5, key=f"age_{i}")

        new_saving_value = col_c2.number_input(f"新的年儲蓄 (名目金額) (0 表示不變)", min_value=0, value=0, key=f"saving_{i}")
        new_return_value = col_c3.number_input(f"新的報酬率 (%) (0.0 表示不變)", min_value=0.0, value=0.0, step=0.1, key=f"return_{i}")

        new_saving = new_saving_value if new_saving_value > 0 else None
        new_return = new_return_value if new_return_value > 0.0 else None

        if new_saving is not None or new_return is not None:
            param_changes.append((change_age, new_saving, new_return))

# --- 執行計算與結果顯示 ---
if st.sidebar.button("開始計算 FIRE 模擬", type="primary"):

    # 1. 在計算前先計算 FIRE 門檻 (現值)
    fire_net_worth_target_current_value = annual_expense / (withdrawal_rate / 100)

    # 2. 進行計算 (傳入 use_loan_for_retirement 和 fire_investment_return 參數)
    df_results, fire_age = calculate_fire_path(
        starting_age,
        current_net_worth,
        annual_expense,
        withdrawal_rate,
        base_annual_saving,
        base_investment_return,
        base_inflation_rate,
        loan_rate,
        use_loan_for_retirement, # 傳遞新參數
        fire_investment_return, # 傳遞新參數
        param_changes,
        max_simulation_age=80
    )

    # 3. 處理圖表顯示
    st.header("📊 模擬結果與圖表")

    # 退休結果宣告
    if fire_age is not None:
        st.balloons()
        st.success(f"恭喜！您預計可以在 **{fire_age} 歲** 達成 FIRE 財富自由！")
        st.info(f"退休所需的 **FIRE 門檻 (以現值計算)** 約為：**{fire_net_worth_target_current_value:,.0f} 元**")
    else:
        st.warning(f"根據您的參數，您可能無法在 80 歲前達成 FIRE 門檻。請調整參數。")


    # --- 圖表 1: FIRE 前/未達成 FIRE 的累積趨勢圖 (高度 800) ---

    # 篩選 FIRE 前的數據 (如果達成 FIRE，則只取到 FIRE 年)
    if fire_age is not None:
        df_pre_fire = df_results[df_results['年齡'] <= fire_age].copy()
        chart1_title = f"💼 工作階段總淨資產累積趨勢 (到 {fire_age} 歲)"
    else:
        # 如果未達成 FIRE，則顯示完整工作階段
        df_pre_fire = df_results.copy()
        chart1_title = "💼 工作階段總淨資產累積趨勢 (未達成 FIRE)"

    df_plot_net_worth = df_pre_fire[['年齡', '淨資產 (名目)', 'FIRE 門檻']].rename(
        columns={'淨資產 (名目)': '總淨資產'}
    )

    # 使用 Plotly Go
    fig1 = go.Figure()

    # 總淨資產線
    fig1.add_trace(go.Scatter(
        x=df_plot_net_worth['年齡'],
        y=df_plot_net_worth['總淨資產'],
        mode='lines+markers',
        name='總淨資產',
        line=dict(width=3, color='blue'),
        hovertemplate='年齡: %{x} 歲<br>淨資產: %{y:,.0f} 元<extra></extra>'
    ))

    # FIRE 門檻線
    fig1.add_trace(go.Scatter(
        x=df_plot_net_worth['年齡'],
        y=df_plot_net_worth['FIRE 門檻'],
        mode='lines',
        name='FIRE 門檻 (名目)',
        line=dict(width=2, dash='dash', color='orange'),
        hovertemplate='年齡: %{x} 歲<br>FIRE 門檻: %{y:,.0f} 元<extra></extra>'
    ))

    # 增加參數變動標註
    if param_changes:
        for age, new_saving, new_return in param_changes:
            change_row = df_results[df_results['年齡'] == age]
            if not change_row.empty:

                fig1.add_vline(x=age, line_width=1, line_dash="dot", line_color="purple",
                               annotation_text=f"變動 @{age} 歲", annotation_position="bottom right",
                               annotation=dict(font_size=10, opacity=0.8))


    fig1.update_layout(
        title=chart1_title,
        height=800,
        xaxis_title='年齡 (歲)',
        yaxis_title='金額 (元, 名目)',
        hovermode="x unified"
    )

    # 增加 FIRE 年齡標註 (僅在達成時)
    if fire_age is not None:
        fig1.add_vline(x=fire_age, line_width=2, line_dash="dash", line_color="red",
                       annotation_text=f"達成 FIRE: {fire_age} 歲", annotation_position="top right")

    st.plotly_chart(fig1, use_container_width=True)


    # --- 圖表 2: 退休後模式趨勢圖 (高度 800)---
    if fire_age is not None:

        df_fire_onwards = df_results[df_results['年齡'] >= fire_age].copy()

        st.subheader(f"📈 退休後財富趨勢 ({fire_age} 歲開始) - 模式: {'貸款 FIRE' if use_loan_for_retirement else '傳統提領'}")

        # 重新計算淨資產 (資產 - 負債)
        df_fire_onwards['總淨資產'] = df_fire_onwards['總資產淨值'] - df_fire_onwards['總負債']

        fig_fire_onwards = go.Figure()

        # 模式判斷，決定繪製哪些線
        if use_loan_for_retirement:
            # 貸款模式：繪製 資產、負債、淨資產

            # 總資產線
            fig_fire_onwards.add_trace(go.Scatter(
                x=df_fire_onwards['年齡'],
                y=df_fire_onwards['總資產淨值'],
                mode='lines+markers',
                name='總資產 (投報率滾動)',
                line=dict(width=3, color='blue'),
                hovertemplate='年齡: %{x} 歲<br>資產: %{y:,.0f} 元<extra></extra>'
            ))

            # 總負債線
            fig_fire_onwards.add_trace(go.Scatter(
                x=df_fire_onwards['年齡'],
                y=df_fire_onwards['總負債'],
                mode='lines+markers',
                name='總負債 (利率滾動)',
                line=dict(width=3, color='red'),
                hovertemplate='年齡: %{x} 歲<br>負債: %{y:,.0f} 元<extra></extra>'
            ))

            # 總淨資產線
            fig_fire_onwards.add_trace(go.Scatter(
                x=df_fire_onwards['年齡'],
                y=df_fire_onwards['總淨資產'],
                mode='lines+markers',
                name='總淨資產',
                line=dict(width=4, color='green', dash='solid'),
                hovertemplate='年齡: %{x} 歲<br>淨資產: %{y:,.0f} 元<extra></extra>'
            ))

            title_text = '退休後資產、負債與淨資產趨勢 (貸款 FIRE 模式)'

        else:
            # 傳統提領模式：只繪製 淨資產 (資產與負債合一)

            # 總淨資產線 (即資產)
            fig_fire_onwards.add_trace(go.Scatter(
                x=df_fire_onwards['年齡'],
                y=df_fire_onwards['總淨資產'],
                mode='lines+markers',
                name='總淨資產 (傳統提領)',
                line=dict(width=4, color='darkgreen', dash='solid'),
                hovertemplate='年齡: %{x} 歲<br>淨資產: %{y:,.0f} 元<extra></extra>'
            ))
            title_text = '退休後淨資產趨勢 (傳統提領模式)'

            # 增加當年支出線
            fig_fire_onwards.add_trace(go.Scatter(
                x=df_fire_onwards['年齡'],
                y=df_fire_onwards['年支出/借款額'],
                mode='lines',
                name='當年生活支出 (名目)',
                line=dict(width=2, dash='dot', color='orange'),
                hovertemplate='年齡: %{x} 歲<br>支出: %{y:,.0f} 元<extra></extra>'
            ))


        fig_fire_onwards.update_layout(
            title=title_text,
            height=800,
            xaxis_title='年齡 (歲)',
            yaxis_title='金額 (元, 名目)',
            hovermode="x unified"
        )

        # 在退休後圖表加上達成 FIRE 的線
        fig_fire_onwards.add_vline(x=fire_age, line_width=2, line_dash="dash", line_color="red",
                                   annotation_text=f"達成 FIRE: {fire_age} 歲", annotation_position="top right")

        st.plotly_chart(fig_fire_onwards, use_container_width=True)


    # 顯示詳細數據
    st.subheader("🔍 詳細模擬數據 (名目價值計算)")

    # 根據是否退休來調整顯示的欄位
    if fire_age is not None and use_loan_for_retirement:
        # 貸款 FIRE 模式下，顯示 資產/負債
        display_cols = ['年齡', '退休模式', '總資產淨值', '總負債', '淨資產 (名目)', 'FIRE 門檻', '年支出/借款額', '變動資訊']
    else:
        # 傳統提領模式或未 FIRE
        display_cols = ['年齡', '退休模式', '淨資產 (名目)', 'FIRE 門檻', '年淨值變動額', '年支出/借款額', '變動資訊']

    st.dataframe(df_results[display_cols].style.format({
        '總資產淨值': '{:,.0f}',
        '總負債': '{:,.0f}',
        '淨資產 (名目)': '{:,.0f}',
        'FIRE 門檻': '{:,.0f}',
        '年淨值變動額': '{:+, .0f}',
        '年支出/借款額': '{:,.0f}'
    }), use_container_width=True)

# 初始說明
else:
    st.info("請在左側欄位輸入參數，然後點擊「開始計算 FIRE 模擬」按鈕。")