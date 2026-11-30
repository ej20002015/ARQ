#pragma once

%{
#include <ARQAdapt/ARQCore/ad_refdata_builders.h>
%}

%include "swig/fluent.i"

ARQ_FLUENT_METHOD(ARQ::RD::RepositoryBuilder_Adapter, fromSource)
ARQ_FLUENT_METHOD(ARQ::RD::LiveRepositoryBuilder_Adapter, fromSource)
ARQ_FLUENT_METHOD(ARQ::RD::LiveRepositoryBuilder_Adapter, withMessagingFeed)

%newobject ARQ::RD::RepositoryBuilder_Adapter::build;
%newobject ARQ::RD::LiveRepositoryBuilder_Adapter::build;

namespace ARQ
{
namespace RD
{

%rename(RepositoryBuilder) RepositoryBuilder_Adapter;

class RepositoryBuilder_Adapter
{
public:
	RepositoryBuilder_Adapter();
	RepositoryBuilder_Adapter& fromSource( const char* dsh );
	Repository_Adapter* build();
};

%rename(LiveRepositoryBuilder) LiveRepositoryBuilder_Adapter;

class LiveRepositoryBuilder_Adapter
{
public:
	LiveRepositoryBuilder_Adapter();
	LiveRepositoryBuilder_Adapter& fromSource( const char* dsh );
	LiveRepositoryBuilder_Adapter& withMessagingFeed( const char* dsh );
	LiveRepository_Adapter* build();
};

}
}
