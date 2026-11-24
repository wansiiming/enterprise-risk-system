"""让 Django 使用 PyMySQL 作为 MySQLdb 驱动。"""
import pymysql

pymysql.install_as_MySQLdb()
