"""Optional manual initializer for the Wheat3D SQLite database."""

from database import DB_PATH, database_status, init_database


if __name__ == "__main__":
    init_database()
    status = database_status()
    print(f"数据库初始化完成：{DB_PATH}")
    print(f"当前任务数：{status['taskCount']}")
