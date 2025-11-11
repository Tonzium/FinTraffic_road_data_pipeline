# Devaus ohje

#### Buildaa kontti:

```python
docker build --no-cache -t kone .
```

ps. muista buildata kontti uudestaan, mikäli teet lisäät koodia lokaalisti tai pullaat koodia pilvestä.

pss. muista poistaa vanhat kontit niin kiintolevy ei täyty turhaan.

#### Aja kontti volumeilla:

```python
docker run --gpus all -p 8888:8888 -v /c/Users/Toni/KAMK/Koneoppiminen/projektiopinnot-2-nilviaeiset:/app kone
```

ps. on tärkeä käyttää volumea, muuten kun kontti kuolee kaikki muutokset häviää.