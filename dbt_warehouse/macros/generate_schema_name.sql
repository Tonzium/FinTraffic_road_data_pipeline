--clean schema organization for medallion architecture.
--What it does:
--If model has schema: use that.
--If model has no schema: use target.schema (from profile).

-- THis overrides the dbt_project.yml model

{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
