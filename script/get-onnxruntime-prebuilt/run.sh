#!/bin/bash

rm -rf install pkg
rm -f ${FILENAME}

wget --no-check-certificate -O ${FILENAME} "${URL}"
test $? -eq 0 || exit 1

unzip -q ${FILENAME} -d pkg
test $? -eq 0 || exit 1

mkdir -p install/${FOLDER}/include install/${FOLDER}/lib
inc=pkg/build/native/include
[ -d pkg/buildTransitive/native/include ] && inc=pkg/buildTransitive/native/include
cp -r ${inc}/. install/${FOLDER}/include/ || exit 1
cp -r pkg/runtimes/${MLC_ONNXRUNTIME_RID}/native/. install/${FOLDER}/lib/ || exit 1
rm -rf pkg

# NuGet ships unversioned names; binaries look up the versioned SONAME/install name
major=${MLC_VERSION%%.*}
cd install/${FOLDER}/lib || exit 1
[ -f libonnxruntime.so ] && ln -sf libonnxruntime.so libonnxruntime.so.${major}
[ -f libonnxruntime.dylib ] && ln -sf libonnxruntime.dylib libonnxruntime.${major}.dylib
cd - > /dev/null

echo "MLC_TMP_INSTALL_FOLDER=$FOLDER" > tmp-run-env.out
