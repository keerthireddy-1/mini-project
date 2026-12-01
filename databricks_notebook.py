# Databricks notebook source
from pyspark.sql import functions as F

# COMMAND ----------
# Upload Fake.csv and True.csv to /FileStore/tables/ first
opts = dict(header=True, inferSchema=True, multiLine=True, escape='"')
fake = spark.read.csv("/FileStore/tables/Fake.csv", **opts).withColumn("label", F.lit(1))
true = spark.read.csv("/FileStore/tables/True.csv", **opts).withColumn("label", F.lit(0))

# COMMAND ----------
df = (
    fake.unionByName(true)
    .withColumn("text", F.concat_ws(" ", F.col("title"), F.col("text")))
    .select("text", "label")
    .dropna()
    .dropDuplicates()
    .withColumn("length", F.length("text"))
)

# COMMAND ----------
display(df.groupBy("label").count())
display(df.groupBy("label").agg(F.avg("length").alias("avg_length")))

# COMMAND ----------
# Export processed data, then download it to misinfo-project/data/processed.csv
df.select("text", "label").toPandas().to_csv("/dbfs/FileStore/processed.csv", index=False)
# Download URL: https://<your-databricks-host>/files/processed.csv