/*
    Seed the ten project cities across six countries. Safe to run repeatedly:
    existing city_key values are never duplicated or deleted.
*/
USE [WeatherDataWarehouse];
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF OBJECT_ID(N'dbo.cities', N'U') IS NOT NULL
   AND COL_LENGTH(N'dbo.cities', N'country') IS NULL
BEGIN
    ALTER TABLE dbo.cities ADD country NVARCHAR(100) NULL;
END
GO

BEGIN TRY
    BEGIN TRANSACTION;

    INSERT INTO dbo.cities (city_name, city_key, country, latitude, longitude)
    SELECT source.city_name, source.city_key, source.country, source.latitude, source.longitude
    FROM (VALUES
        (N'Cairo',          'cairo',      N'Egypt',                CAST(30.044400 AS DECIMAL(9,6)), CAST(31.235700  AS DECIMAL(9,6))),
        (N'Alexandria',     'alexandria', N'Egypt',                CAST(31.200100 AS DECIMAL(9,6)), CAST(29.918700  AS DECIMAL(9,6))),
        (N'Mansoura',       'mansoura',   N'Egypt',                CAST(31.040900 AS DECIMAL(9,6)), CAST(31.378500  AS DECIMAL(9,6))),
        (N'Aswan',          'aswan',      N'Egypt',                CAST(24.088900 AS DECIMAL(9,6)), CAST(32.899800  AS DECIMAL(9,6))),
        (N'Port Said',      'port_said',  N'Egypt',                CAST(31.265300 AS DECIMAL(9,6)), CAST(32.301900  AS DECIMAL(9,6))),
        (N'Makkah',         'makkah',     N'Saudi Arabia',         CAST(21.389100 AS DECIMAL(9,6)), CAST(39.857900  AS DECIMAL(9,6))),
        (N'Dubai',          'dubai',      N'United Arab Emirates', CAST(25.204800 AS DECIMAL(9,6)), CAST(55.270800  AS DECIMAL(9,6))),
        (N'Tokyo',          'tokyo',      N'Japan',                CAST(35.676200 AS DECIMAL(9,6)), CAST(139.650300 AS DECIMAL(9,6))),
        (N'Houston, Texas', 'houston',    N'United States',        CAST(29.760400 AS DECIMAL(9,6)), CAST(-95.369800 AS DECIMAL(9,6))),
        (N'Berlin',         'berlin',     N'Germany',              CAST(52.520000 AS DECIMAL(9,6)), CAST(13.405000  AS DECIMAL(9,6)))
    ) AS source (city_name, city_key, country, latitude, longitude)
    WHERE NOT EXISTS (SELECT 1 FROM dbo.cities AS target WHERE target.city_key = source.city_key);

    COMMIT TRANSACTION;
    PRINT 'City seed completed successfully (10 cities across 6 countries).';
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO

SELECT city_id, city_name, city_key, country, latitude, longitude FROM dbo.cities ORDER BY city_id;
GO
