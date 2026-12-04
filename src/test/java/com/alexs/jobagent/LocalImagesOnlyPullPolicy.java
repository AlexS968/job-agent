package com.alexs.jobagent;

import org.testcontainers.images.ImagePullPolicy;
import org.testcontainers.utility.DockerImageName;

/** Opt-in offline test policy: a missing local image fails instead of downloading. */
public final class LocalImagesOnlyPullPolicy implements ImagePullPolicy {
    @Override
    public boolean shouldPull(DockerImageName imageName) {
        return false;
    }
}
