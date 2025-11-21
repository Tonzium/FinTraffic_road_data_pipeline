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

#### list available tables
uv run dbt list --project-dir dbt_warehouse --profiles-dir dbt_warehouse

#### run dbt and create duckdb file
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select lam_raw

#### execute query
uv run python dbt_warehouse/tests/test_queries.py  # sql query
uv run python dbt_warehouse/tests/test_columns.py  # sql query for more detailed column info

#### generate docs
uv run dbt docs generate --project-dir dbt_warehouse --profiles-dir dbt_warehouse

#### serve docs
uv run dbt docs serve --project-dir dbt_warehouse --profiles-dir dbt_warehouse