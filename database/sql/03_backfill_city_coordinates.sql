/*
    03_backfill_city_coordinates.sql : non-destructive country & coordinate backfill

    Populates NULL country, latitude, and longitude values in dbo.cities using the
    verified metadata defined in extraction/config.py for all 10 cities across 6 countries.
    Safe to run repeatedly: only NULL fields are updated; existing non-NULL values
    are left untouched.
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

    UPDATE c
    SET
        c.country   = COALESCE(c.country,   src.country),
        c.latitude  = COALESCE(c.latitude,  src.latitude),
        c.longitude = COALESCE(c.longitude, src.longitude)
    FROM dbo.cities AS c
    INNER JOIN (VALUES
        ('cairo',      N'Egypt',                CAST(30.044400 AS DECIMAL(9,6)), CAST(31.235700  AS DECIMAL(9,6))),
        ('alexandria', N'Egypt',                CAST(31.200100 AS DECIMAL(9,6)), CAST(29.918700  AS DECIMAL(9,6))),
        ('mansoura',   N'Egypt',                CAST(31.040900 AS DECIMAL(9,6)), CAST(31.378500  AS DECIMAL(9,6))),
        ('aswan',      N'Egypt',                CAST(24.088900 AS DECIMAL(9,6)), CAST(32.899800  AS DECIMAL(9,6))),
        ('port_said',  N'Egypt',                CAST(31.265300 AS DECIMAL(9,6)), CAST(32.301900  AS DECIMAL(9,6))),
        ('makkah',     N'Saudi Arabia',         CAST(21.389100 AS DECIMAL(9,6)), CAST(39.857900  AS DECIMAL(9,6))),
        ('dubai',      N'United Arab Emirates', CAST(25.204800 AS DECIMAL(9,6)), CAST(55.270800  AS DECIMAL(9,6))),
        ('tokyo',      N'Japan',                CAST(35.676200 AS DECIMAL(9,6)), CAST(139.650300 AS DECIMAL(9,6))),
        ('houston',    N'United States',        CAST(29.760400 AS DECIMAL(9,6)), CAST(-95.369800 AS DECIMAL(9,6))),
        ('berlin',     N'Germany',              CAST(52.520000 AS DECIMAL(9,6)), CAST(13.405000  AS DECIMAL(9,6)))
    ) AS src (city_key, country, latitude, longitude)
        ON c.city_key = src.city_key
    WHERE c.country IS NULL OR c.latitude IS NULL OR c.longitude IS NULL;

    COMMIT TRANSACTION;
    PRINT 'City country & coordinates backfill completed successfully.';
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
