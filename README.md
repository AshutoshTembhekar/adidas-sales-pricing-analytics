# Adidas Executive Commercial Intelligence & Pricing Elasticity Dashboard

An executive-level commercial analytics platform built with Python, Streamlit, and Plotly to analyze **$120.0M in revenue**, **$33.2M in operating profit**, and **2.48M units sold** across **9,637 multi-channel retail transactions**. Designed with a custom Obsidian Dark design system, the application delivers actionable business intelligence across two core views—**Executive Overview** and **Pricing Elasticity & Products**—backed by a decoupled pricing engine (`src/pricing_engine.py`), an interactive **Promotional Discount Break-Even Simulator**, offline `pytest` verification, and a containerized Docker runtime.

🔗 **Live Interactive Simulator & Tier Explorer:** [https://ashutoshtembhekar.github.io/adidas-sales-pricing-analytics/](https://ashutoshtembhekar.github.io/adidas-sales-pricing-analytics/)

---

## 📸 Executive Dashboard Views

### 1. Executive Performance Overview
Comprehensive multi-year financial trajectory, geographic sales distribution, product category breakdown, and top-performing revenue drivers.

![Adidas Sales Dashboard Overview](adidas_sales_dashboard.png)

### 2. Pricing Elasticity & Margin Optimization
Granular analysis of transaction-level price elasticity, commercial price-tier performance, within-segment elasticity (`Sales Channel × Product Category`), and promotional discount break-even thresholds.

![Pricing Elasticity Analysis](pricing_elasticity_analysis_dashboard.png)

---

## 💼 Key Strategic Insights

* **The $50–$70 Sweet Spot:** The **Premium tier ($50–$70)** serves as the core profit engine, generating **$49.37M (41.1% of total revenue)** at the portfolio's highest revenue-weighted operating margin of **29.5%**.
* **Promotional Discount Guardrails:** Using break-even margin analysis ($\Delta Q_{\text{BE}} = \frac{-\Delta P}{\text{Margin} + \Delta P}$), a **10% blanket price cut** on the 29.5%-margin Premium tier requires a **+51.3% unit volume lift** just to keep operating profit unchanged—making broad discounting margin-destructive outside high-elasticity segments.
* **High-End Margin Compression:** Pricing above **$70** leads to steep volume erosion (150,538 units) and margin contraction to **26.4%**, reflecting markdown pressure and consumer price resistance.
* **Footwear Market Dominance:** Footwear drives over **66%** of total revenue in peak periods, led by **Men's Street Footwear** ($27.7M multi-year revenue at a 29.9% operating margin).
* **Channel Sensitivity Variance:** Estimating elasticity within `Sales Channel × Product Category` segments controls for cross-product composition bias—confirming that **Outlet** shoppers exhibit elastic demand ($|\text{PED}| > 1.0$), rewarding targeted promotions, while **In-store** retail captures higher average unit prices ($48.82) and peak transaction profitability (35.8%).

---

## 📐 Mathematical Formulation & Financial Metrics

### 1. Financial Performance & Revenue-Weighted Operating Margin
For a cleaned transaction set $T$ ($P_i > 0, Q_i > 0$), where each transaction $i \in T$ has price per unit $P_i$, units sold $Q_i$, total revenue $R_i = P_i \cdot Q_i$, and operating profit $\Pi_i$:

$$\text{Total Revenue } (R) = \sum_{i \in T} P_i \cdot Q_i$$

$$\text{Total Operating Profit } (\Pi) = \sum_{i \in T} \Pi_i$$

$$\text{Operating Margin } (OM) = \left( \frac{\sum_{i \in T} \Pi_i}{\sum_{i \in T} P_i \cdot Q_i} \right) \times 100$$

### 2. Year-over-Year (YoY) Growth Kinetics
Let $M_{\text{CY}}$ denote any aggregated metric in Current Year (2021) and $M_{\text{PY}}$ in Prior Year (2020):

$$\Delta M_{\text{YoY}} (\%) = \left( \frac{M_{\text{CY}} - M_{\text{PY}}}{M_{\text{PY}}} \right) \times 100, \qquad \Delta OM_{\text{YoY}} (\text{pts}) = OM_{\text{CY}} - OM_{\text{PY}}$$

### 3. Log-Log Econometric Price Elasticity of Demand (PED)
Demand responsiveness within sales channels and product categories is estimated via Ordinary Least Squares (OLS) regression over the log-transformed demand curve:

$$\ln(Q_i) = \alpha + \beta \ln(P_i) + \varepsilon_i$$

$$\text{PED} = \beta = \frac{N \sum (\ln P_i \cdot \ln Q_i) - (\sum \ln P_i)(\sum \ln Q_i)}{N \sum (\ln P_i)^2 - (\sum \ln P_i)^2}$$

* $|\text{PED}| > 1.0 \implies$ **Elastic Demand** (e.g., Outlet Apparel & Outlet Footwear: price reductions yield proportionately higher unit volume).
* $|\text{PED}| \le 1.0 \implies$ **Inelastic Demand** (e.g., Online & In-store full-price tiers: price cuts erode unit margin faster than volume grows).

### 4. Promotional Break-Even Volume Lift
For a proposed relative price change $\Delta P$ (e.g., $-0.10$ for a 10% discount) on a tier with baseline operating margin $M_0$:

$$\Delta Q_{\text{BE}} = \frac{-\Delta P}{M_0 + \Delta P}$$

### 5. Commercial Price Tier Segmentation

| Tier | Price Range | Units Sold | Total Revenue | Operating Margin | Strategic Mandate |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Budget** | < $35 | 541,601 | $15.45M | 25.4% | Volume acquisition & market penetration |
| **Core** | $35 – $50 | 959,088 | $42.80M | 26.7% | High-turnover mass market assortment |
| **Premium** | $50 – $70 | 824,384 | $49.37M | 29.5% | Primary margin & revenue driver |
| **High-End** | $70+ | 150,538 | $12.37M | 26.4% | Specialized & premium capsule drops |

---

## 🏗️ System Architecture & Repository Map

```mermaid
flowchart LR
    subgraph Data["Data & Assets"]
        CSV["Adidas US Sales.csv\n(9,637 Clean Transactions)"]
        IMG["adidas_logo.png & Dashboard PNGs"]
    end

    subgraph Core["Pricing & Econometrics Engine (src/)"]
        ENG["src/pricing_engine.py\n• Weighted Operating Margin\n• Log-Log OLS Elasticity (PED)\n• Break-Even Discount Lift"]
    end

    subgraph QA["Verification & Runtime"]
        TEST["tests/test_pricing_engine.py\n(Offline pytest Suite)"]
        DOCK["Dockerfile & docker-compose.yml\n(Multi-Stage Non-Root Container)"]
    end

    subgraph Delivery["Interactive Presentation Layer"]
        APP["app.py\n(Streamlit + Plotly Dark UI)"]
        PAGES["docs/index.html\n(GitHub Pages Live Simulator)"]
    end

    CSV --> ENG
    ENG --> TEST
    ENG --> APP
    IMG --> APP
    APP --> DOCK
    TEST --> DOCK
    ENG -.-> PAGES
```

---

## 🛠️ Technology Stack

* **Analytics & Econometrics Engine:** Python 3.12, Pandas, NumPy (`src/pricing_engine.py`)
* **Interactive Dashboard:** Streamlit (`st.tabs`, `st.sidebar`, `st.columns`, `st.cache_data`) & Plotly (`go.Scatter`, `go.Pie`, `go.Bar`, `px.choropleth`, `px.scatter`)
* **Static Web Companion:** HTML5, CSS3, Plotly.js (`docs/index.html` for GitHub Pages)
* **Testing & Containerization:** `pytest`, Multi-Stage `Dockerfile`, `docker-compose.yml`

---

## 🚀 Setup & Execution

### Local Python Environment
1. **Clone the Repository:**
   ```bash
   git clone [https://github.com/AshutoshTembhekar/adidas-sales-pricing-analytics.git](https://github.com/AshutoshTembhekar/adidas-sales-pricing-analytics.git)
   cd adidas-sales-pricing-analytics
   ```
2. **Install Dependencies:**
   ```powershell
   py -m pip install -r requirements.txt
   ```
3. **Run Offline Unit Tests:**
   ```powershell
   $env:PYTHONPATH="."; py -m pytest -v
   ```
4. **Launch Dashboard:**
   ```powershell
   py -m streamlit run app.py
   ```
   Navigate to `http://localhost:8501` in your browser.

### Docker Execution
```bash
# Build and launch the containerized dashboard
docker compose up --build

# Run the isolated pytest verification stage
docker compose --profile test run --rm tests
```

---

## 📄 License

Distributed under the **MIT License**. See [LICENSE](LICENSE) for details.

## 👤 Author

**Ashutosh Tembhekar** — Data Analytics & Engineering  
[LinkedIn](https://www.linkedin.com/in/ashutoshtembhekar/) • [GitHub](https://github.com/AshutoshTembhekar)