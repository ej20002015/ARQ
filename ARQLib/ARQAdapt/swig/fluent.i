#pragma once

// Apply only to instance methods that return *this.
%define ARQ_FLUENT_METHOD(TYPE, METHOD)
#ifdef SWIGCSHARP
%typemap(csout, excode=SWIGEXCODE) TYPE& TYPE::METHOD {
    $imcall;$excode
    return this;
}
#endif
#ifdef SWIGPYTHON
%pythonappend TYPE::METHOD %{
    return self
%}
#endif
%enddef
