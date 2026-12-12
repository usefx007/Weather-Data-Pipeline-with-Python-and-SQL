/*
    04_create_dashboard_readonly_user.sql : idempotent read-only dashboard user

    Creates a dedicated SQL Server login and WeatherDataWarehouse database user
    granted strictly db_datareader privileges for the Streamlit dashboard.

    Requires sqlcmd scripting variables:
        -v DASHBOARD_DB_USER="weather_dashboard_ro" DASHBOARD_DB_PASSWORD="..."

    Safe to run repeatedly: never drops logins/users, never modifies tables or data.
*/
USE [master];
GO
SET NOCOUNT ON;
GO

DECLARE @login_name SYSNAME = N'$(DASHBOARD_DB_USER)';
DECLARE @password   NVARCHAR(256) = N'$(DASHBOARD_DB_PASSWORD)';

IF LEN(LTRIM(RTRIM(@login_name))) = 0 OR LEN(LTRIM(RTRIM(@password))) = 0
BEGIN
    PRINT 'DASHBOARD_DB_USER or DASHBOARD_DB_PASSWORD not supplied; skipping read-only login setup.';
    RETURN;
END;

IF LOWER(@login_name) = N'sa'
BEGIN
    PRINT 'DASHBOARD_DB_USER is sa; skipping dedicated read-only login creation.';
    RETURN;
END;

DECLARE @sql NVARCHAR(MAX);

IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = @login_name)
BEGIN
    SET @sql = N'CREATE LOGIN ' + QUOTENAME(@login_name)
             + N' WITH PASSWORD = ' + QUOTENAME(@password, '''')
             + N', CHECK_POLICY = ON, CHECK_EXPIRATION = OFF, DEFAULT_DATABASE = [WeatherDataWarehouse];';
    EXEC sp_executesql @sql;
    PRINT 'Created read-only SQL login.';
END
ELSE
BEGIN
    SET @sql = N'ALTER LOGIN ' + QUOTENAME(@login_name)
             + N' WITH PASSWORD = ' + QUOTENAME(@password, '''') + N';';
    EXEC sp_executesql @sql;
    PRINT 'Synchronized existing read-only SQL login password.';
END;
GO

USE [WeatherDataWarehouse];
GO
SET NOCOUNT ON;
GO

DECLARE @user_name SYSNAME = N'$(DASHBOARD_DB_USER)';
DECLARE @sql       NVARCHAR(MAX);

IF LEN(LTRIM(RTRIM(@user_name))) = 0 OR LOWER(@user_name) = N'sa'
    RETURN;

IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = @user_name)
BEGIN
    SET @sql = N'CREATE USER ' + QUOTENAME(@user_name)
             + N' FOR LOGIN ' + QUOTENAME(@user_name)
             + N' WITH DEFAULT_SCHEMA = [dbo];';
    EXEC sp_executesql @sql;
    PRINT 'Created read-only database user in WeatherDataWarehouse.';
END;

IF NOT EXISTS (
    SELECT 1
    FROM sys.database_role_members AS drm
    INNER JOIN sys.database_principals AS r ON drm.role_principal_id = r.principal_id
    INNER JOIN sys.database_principals AS m ON drm.member_principal_id = m.principal_id
    WHERE r.name = N'db_datareader' AND m.name = @user_name
)
BEGIN
    SET @sql = N'ALTER ROLE [db_datareader] ADD MEMBER ' + QUOTENAME(@user_name) + N';';
    EXEC sp_executesql @sql;
    PRINT 'Granted db_datareader to dashboard user.';
END;
GO
