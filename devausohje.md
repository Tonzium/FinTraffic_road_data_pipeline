# Devaus ohje

#### Buildaa kontti:

```python
docker build --no-cache -t kone .
```

#### Aja kontti volumeilla:

```python
docker run --rm --gpus all -p 8888:8888 -v "$(pwd):/app" kone
```

ps. on tärkeä käyttää volumea, muuten kun kontti kuolee kaikki muutokset häviää.

Kun aloitat työskentelyn

```bash
git pull
docker run --rm --gpus all -p 8888:8888 -v "$(pwd):/app" kone
```

Kaiken pitäisi toimia niin ettei uutta buildia tarvita PAITSI; mikäli
- pyproject.toml muuttuu
- riippuvuudet muuttuu
- python versio muuttuu