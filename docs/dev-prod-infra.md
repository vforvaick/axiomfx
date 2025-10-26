Dev & Testing
Macbook M3 8GB

Production
OS: Ubuntu 22.04 LTS (headless)
Runtime: Python 3.10 + Docker Compose
Data: Dukascopy → Parquet (local SSD)
Execution: CCXT (OANDA) or ib_insync (IBKR)
Monitoring: Grafana + InfluxDB + Telegram
Reliability: systemd, UPS, wired network, no GUI
