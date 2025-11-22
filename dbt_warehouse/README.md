Welcome to your new dbt project!

### Using the starter project

Try running the following commands:
- dbt run
- dbt test


### Resources:
- Learn more about dbt [in the docs](https://docs.getdbt.com/docs/introduction)
- Check out [Discourse](https://discourse.getdbt.com/) for commonly asked questions and answers
- Join the [chat](https://community.getdbt.com/) on Slack for live discussions and support
- Find [dbt events](https://events.getdbt.com) near you
- Check out [the blog](https://blog.getdbt.com/) for the latest news on dbt's development and best practices


### Commands for dbt

#### Debug and test connection
uv run dbt debug --project-dir dbt_warehouse --profiles-dir dbt_warehouse

#### List available models and sources
uv run dbt list --project-dir dbt_warehouse --profiles-dir dbt_warehouse  
uv run dbt list --project-dir dbt_warehouse --profiles-dir dbt_warehouse --resource-type source  

#### Run specific bronze models
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select lam_raw  
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select weather_raw  
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select stations_raw  
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select holidays_raw  

#### Run all bronze models
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse  

#### Run tests
uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse  
uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select lam_raw  
uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select weather_raw  
uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select stations_raw  
uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select holidays_raw  

#### Execute custom test queries  
uv run python dbt_warehouse/tests/test_queries.py  
uv run python dbt_warehouse/tests/test_columns.py  

#### Generate and serve documentation (with lineage graph)
uv run dbt docs generate --project-dir dbt_warehouse --profiles-dir dbt_warehouse  
uv run dbt docs serve --project-dir dbt_warehouse --profiles-dir dbt_warehouse  
# Opens at http://localhost:8080 - click the blue graph icon to see data lineage  

#### Compile a model (useful for debugging SQL)  
uv run dbt compile --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select lam_raw  