FROM mysql:8.0

COPY config/my.cnf /etc/mysql/conf.d/
RUN echo "CREATE DATABASE IF NOT EXISTS ssai_analysis DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;" > /docker-entrypoint-initdb.d/init.sql

EXPOSE 3306
