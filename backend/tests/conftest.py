import os

# 必须在任何 app 模块导入之前设置，确保测试使用独立数据库
os.environ["DATABASE_URL"] = "sqlite:///./test_ai_customer_service.sqlite3"
