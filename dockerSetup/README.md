# Docker Setup

## Build

```csh
./build_image.csh
```

## Run

```csh
./run_image.csh <DISPLAY>
```

For example:

```csh
./run_image.csh localhost:10.0
```

## Push to DVT Registry

```csh
docker tag rockylinux-chatbot:latest dvt-dockers.wv.mentorg.com:5555/va/base-images/rockylinux-chatbot:1
docker push dvt-dockers.wv.mentorg.com:5555/va/base-images/rockylinux-chatbot:1
```

## Pull from DVT Registry

```csh
docker pull dvt-dockers.wv.mentorg.com:5000/va/base-images/rockylinux-chatbot:1
```
